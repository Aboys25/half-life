#!/usr/bin/env python3
"""Audit the cohort log and evaluate the PROTOCOL.md checkpoint, read-only.

    python3 scripts/audit.py                 # human report, now
    python3 scripts/audit.py --json          # machine report
    python3 scripts/audit.py --log data/cohort.jsonl --as-of 2026-12-13T13:00:00Z

Makes no API calls and writes nothing. Definitions are PROTOCOL.md's; the
only operationalisation added here is spelled out: "collector ran
continuously >= 24 hours" is measured as a stretch of polls (any instant
that enrolled, checked or recorded a run) with no gap over 60 minutes,
cadence being 30; "24h checks resolved, healthily two digits" is measured
as >= 10 raw 24h checks resolved to alive/dead/migrated, with the
Kaplan-Meier 24h risk set printed beside it and required to be > 0 so the
curve actually exists at 24h. The fourth checkpoint condition (the team's
first-priority project was not delayed) is not in this log and is reported
as NOT IN LOG for a human to answer, never guessed.

Per horizon: resolved = alive + dead + migrated/withdrawn checks;
censored_primary = migrated/withdrawn (censored in the primary curve);
unobservable is its own column; pending = enrolled, not terminal before
that age, no check at that age yet, split into due (birth + age <= as-of)
and not yet due. Raw check counts and the KM risk set differ on purpose:
the risk set also requires being known alive at the previous age.
"""

import argparse
import json
import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from halflife.cohort import collection_integrity, kaplan_meier, pool_rows  # noqa: E402
from halflife.collector import CHECK_AGES_HOURS, CohortLog, parse_iso  # noqa: E402

TERMINAL = ("dead", "migrated_or_withdrawn")


def longest_stretch_hours(stamps, max_gap_minutes=60):
    best = (0.0, None, None)
    start = None
    previous = None
    for stamp in stamps:
        if start is None or (parse_iso(stamp) - parse_iso(previous)
                             ).total_seconds() / 60 > max_gap_minutes:
            start = stamp
        hours = (parse_iso(stamp) - parse_iso(start)).total_seconds() / 3600
        if hours > best[0]:
            best = (round(hours, 2), start, stamp)
        previous = stamp
    return {"hours": best[0], "from_utc": best[1], "until_utc": best[2],
            "max_gap_minutes_allowed": max_gap_minutes}


def audit(records, as_of, chain):
    rows = pool_rows(records)
    curve = {p["age_hours"]: p for p in kaplan_meier(rows)}
    integrity = collection_integrity(records)
    horizons = {}
    for age in CHECK_AGES_HOURS:
        counts, terminal_before, pending_due, pending_not_due = Counter(), 0, 0, 0
        for row in rows:
            earlier = [row["checks"][f"h{a}"]["outcome"]
                       for a in CHECK_AGES_HOURS if a < age
                       and f"h{a}" in row["checks"]]
            check = row["checks"].get(f"h{age}")
            if check:
                counts[check["outcome"]] += 1
            elif any(o in TERMINAL for o in earlier):
                terminal_before += 1
            elif parse_iso(row["pool_created_at_utc"]) + timedelta(
                    hours=age) <= as_of:
                pending_due += 1
            else:
                pending_not_due += 1
        horizons[f"h{age}"] = {
            "age_hours": age,
            "checks": sum(counts.values()),
            "resolved": sum(counts[o] for o in ("alive",) + TERMINAL),
            "dead": counts["dead"], "alive": counts["alive"],
            "censored_primary_migrated": counts["migrated_or_withdrawn"],
            "unobservable": counts["unobservable"],
            "terminal_before_this_age": terminal_before,
            "pending_due": pending_due,
            "pending_not_yet_due": pending_not_due,
            "km_at_risk": curve[age]["at_risk"],
            "km_survival": curve[age]["survival"],
            "km_survival_ci95": curve[age]["survival_ci95"],
            "km_small_risk_set": curve[age]["small_risk_set"],
        }
    stamps = integrity["poll_timestamps_utc"]
    stretch = longest_stretch_hours(stamps)
    h24 = horizons["h24"]
    lags = sorted((parse_iso(r["checked_at_utc"]) - parse_iso(r["due_at_utc"])
                   ).total_seconds() / 60
                  for r in records if r["type"] == "check")
    return {
        "as_of_utc": as_of.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "records": len(records),
        "records_by_type": dict(Counter(r["type"] for r in records)),
        "pools_enrolled": len(rows),
        "chain_valid": chain[0], "chain": chain[1],
        "first_poll_utc": stamps[0] if stamps else None,
        "last_poll_utc": stamps[-1] if stamps else None,
        "minutes_since_last_poll": (
            round((as_of - parse_iso(stamps[-1])).total_seconds() / 60, 1)
            if stamps else None),
        "polls": integrity["polls"],
        "polls_missing_run_record": integrity["polls_missing_run_record"],
        "collection_gaps_over_60min": integrity["collection_gaps_over_60min"],
        "longest_continuous_stretch": stretch,
        "check_lag_minutes": {
            "n": len(lags),
            "median": round(lags[len(lags) // 2], 1) if lags else None,
            "max": round(lags[-1], 1) if lags else None},
        "statuses": dict(Counter(r["status"] for r in rows)),
        "horizons": horizons,
        "gate": {
            "1_collector_continuous_24h": {
                "pass": stretch["hours"] >= 24, "evidence": stretch},
            "2_24h_resolved_two_digits_and_curve": {
                "pass": h24["resolved"] >= 10 and h24["km_at_risk"] > 0,
                "evidence": h24,
                "warning_small_km_risk_set": h24["km_at_risk"] < 10},
            "3_daily_report_and_dataset": {
                "pass": None,
                "evidence": "check docs/reports/ + docs/downloads/ after "
                            "`python3 -m halflife build`; not a log fact"},
            "4_first_priority_project_not_delayed": {
                "pass": None, "evidence": "NOT IN LOG - human answers this"},
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", default=os.path.join(ROOT, "data", "cohort.jsonl"))
    ap.add_argument("--as-of", default=None, help="ISO UTC; default now")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    log = CohortLog(args.log)
    as_of = parse_iso(args.as_of) if args.as_of else datetime.now(timezone.utc)
    result = audit(log.records, as_of, log.verify())
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    r = result
    print(f"Half-Life audit as of {r['as_of_utc']}  (log: {args.log})")
    print(f"records {r['records']} {r['records_by_type']} | pools "
          f"{r['pools_enrolled']} | chain valid: {r['chain_valid']} ({r['chain']})")
    print(f"polls {r['polls']} {r['first_poll_utc']} -> {r['last_poll_utc']} "
          f"({r['minutes_since_last_poll']} min ago) | missing run record: "
          f"{r['polls_missing_run_record'] or 'none'}")
    print(f"gaps >60min: {r['collection_gaps_over_60min'] or 'none'}")
    print(f"longest continuous stretch: {r['longest_continuous_stretch']}")
    print(f"check lag minutes: {r['check_lag_minutes']} | statuses {r['statuses']}")
    print(f"{'age':>5} {'checks':>6} {'resolv':>6} {'dead':>5} {'alive':>5} "
          f"{'censMig':>7} {'unobs':>5} {'termBef':>7} {'pendDue':>7} "
          f"{'notDue':>6} {'KM risk':>7} {'KM survival':>11}")
    for h in r["horizons"].values():
        print(f"{h['age_hours']:>4}h {h['checks']:>6} {h['resolved']:>6} "
              f"{h['dead']:>5} {h['alive']:>5} "
              f"{h['censored_primary_migrated']:>7} {h['unobservable']:>5} "
              f"{h['terminal_before_this_age']:>7} {h['pending_due']:>7} "
              f"{h['pending_not_yet_due']:>6} {h['km_at_risk']:>7} "
              f"{str(h['km_survival']):>11}"
              + ("  small risk set" if h["km_small_risk_set"] else ""))
    for name, g in r["gate"].items():
        print(f"gate {name}: "
              f"{'PASS' if g['pass'] else 'FAIL' if g['pass'] is False else 'MANUAL'}"
              f"  {g['evidence'] if g['pass'] is None else ''}"
              + ("  WARNING small KM risk set"
                 if g.get("warning_small_km_risk_set") else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
