"""Cohort rows and survival mathematics. PROTOCOL.md is the contract.

Discrete-time Kaplan–Meier over the fixed check ages, because that is what
the data actually are: interval-censored checks, not continuous watching.
A pool contributes an interval when it was known alive at the previous
check age and resolved at this one; an unobservable check removes it from
that interval (censored at the last age it was known alive) but a later
check that measures it alive puts it back in the next risk set — a gap is
a gap, not a disappearance. Migration is censored in
the primary curve and a death in the sensitivity curve; both are always
published, because the distance between them is the honest size of the
"did it migrate or die?" uncertainty.
"""

import math
import statistics

from .collector import CHECK_AGES_HOURS, TERMINAL, parse_iso

SMALL_RISK = 10

DIMENSIONS = {
    "reserve_usd": {"label": "Starting reserve", "kind": "buckets",
                    "buckets": [(0, 1000, "<$1k"), (1000, 2500, "$1–2.5k"),
                                (2500, 10000, "$2.5–10k"), (10000, None, ">$10k")]},
    "dex": {"label": "DEX / venue", "kind": "category"},
    "birth_hour_utc": {"label": "Hour of birth (UTC)", "kind": "buckets",
                       "buckets": [(0, 6, "00–05"), (6, 12, "06–11"),
                                   (12, 18, "12–17"), (18, 24, "18–23")]},
    "exit_impact_500_pct": {"label": "Estimated $500 exit impact at birth",
                            "kind": "buckets",
                            "buckets": [(0, 10, "<10%"), (10, 25, "10–25%"),
                                        (25, 40, "25–40%"), (40, None, "≥40%")]},
    "enrollment_age_minutes": {"label": "Age at enrollment", "kind": "buckets",
                               "buckets": [(0, 2, "<2 min"), (2, 5, "2–5 min"),
                                           (5, None, ">5 min")]},
}


def pool_rows(records):
    """One row per enrolled pool: birth state, every check, final status."""
    rows = {}
    for r in records:
        if r["type"] == "enrollment":
            row = {k: r.get(k) for k in (
                "pool_address", "pool_name", "dex", "base_token_id",
                "pool_created_at_utc", "enrolled_at_utc",
                "enrollment_age_minutes", "price_usd", "reserve_usd",
                "fdv_usd", "volume_h1_usd", "buys_h1", "sells_h1",
                "unique_traders_h1", "exit_impact_500_pct",
                "geckoterminal_url")}
            row["birth_hour_utc"] = int(r["pool_created_at_utc"][11:13])
            row["checks"] = {}
            rows[r["pool_address"]] = row
    for r in records:
        if r["type"] == "check" and r["pool_address"] in rows:
            rows[r["pool_address"]]["checks"][f"h{r['age_hours']}"] = {
                "outcome": r["outcome"], "leg": r["leg"], "reason": r["reason"],
                "due_at_utc": r["due_at_utc"], "checked_at_utc": r["checked_at_utc"],
                **r["evidence"]}
    for row in rows.values():
        row.update(_final_status(row))
    return sorted(rows.values(), key=lambda x: x["pool_created_at_utc"])


def _final_status(row):
    """Status for the dataset: terminal outcome + interval, or censoring."""
    last_alive, status, interval, leg = 0, "in_follow_up", None, None
    for age in CHECK_AGES_HOURS:
        check = row["checks"].get(f"h{age}")
        if check is None:
            break
        if check["outcome"] == "alive":
            last_alive, status = age, "in_follow_up"
            continue
        if check["outcome"] in TERMINAL:
            status, interval, leg = check["outcome"], [last_alive, age], check["leg"]
            break
        # Unobservable does not end follow-up (PROTOCOL.md): the cumulative
        # window means a later check can still resolve the pool, and only a
        # pool still unobservable at its last due check stays censored.
        status = "censored_unobservable"
    else:
        status = "survived_all_checks" if last_alive == CHECK_AGES_HOURS[-1] else status
    return {"status": status, "event_interval_hours": interval,
            "event_leg": leg, "last_known_alive_hours": last_alive}


def kaplan_meier(rows, migration_as_death=False):
    """Product-limit survival at each check age, with the full accounting.

    Risk set at an age = pools known alive at the previous age (enrollment
    counts as alive at 0) whose check at this age resolved to alive, dead
    or migrated. Unobservable and not-yet-due are printed, never absorbed.
    Greenwood standard error; survival is None once a risk set is empty —
    a curve that continues past its data is decoration.
    """
    points, survival, greenwood, previous = [], 1.0, 0.0, 0
    eligible = list(rows)
    for age in CHECK_AGES_HOURS:
        resolved, unobservable, not_due = [], 0, 0
        for row in eligible:
            check = row["checks"].get(f"h{age}")
            if check is None:
                not_due += 1
            elif check["outcome"] == "unobservable":
                unobservable += 1
            else:
                resolved.append(row)
        deaths = sum(1 for r in resolved
                     if r["checks"][f"h{age}"]["outcome"] == "dead"
                     or (migration_as_death and
                         r["checks"][f"h{age}"]["outcome"] == "migrated_or_withdrawn"))
        migrated = sum(1 for r in resolved
                       if r["checks"][f"h{age}"]["outcome"] == "migrated_or_withdrawn")
        n = len(resolved)
        if n and survival is not None:
            hazard = deaths / n
            survival = survival * (1 - hazard)
            if n > deaths:
                greenwood += deaths / (n * (n - deaths))
            se = survival * math.sqrt(greenwood) if greenwood else 0.0
            ci = [round(max(0.0, survival - 1.96 * se), 4),
                  round(min(1.0, survival + 1.96 * se), 4)]
        else:
            hazard, survival, ci = None, None, None
        points.append({
            "age_hours": age, "interval_hours": [previous, age],
            "at_risk": n, "deaths": deaths, "migrated_or_withdrawn": migrated,
            "unobservable": unobservable, "not_yet_due_or_unchecked": not_due,
            "hazard": round(hazard, 4) if hazard is not None else None,
            "survival": round(survival, 4) if survival is not None else None,
            "survival_ci95": ci, "small_risk_set": n < SMALL_RISK})
        # Next interval: pools known alive at this age (PROTOCOL.md risk
        # set), taken from the whole cohort — a pool unobservable at an
        # earlier age but measured alive here is known alive here, even
        # though the interval it was missing from stays missing.
        eligible = [r for r in rows
                    if (r["checks"].get(f"h{age}") or {}).get("outcome") == "alive"]
        previous = age
    return points


def median_half_life(points):
    measured = [(0, 1.0)] + [(p["age_hours"], p["survival"]) for p in points
                             if p["survival"] is not None]
    if len(measured) < 2:
        return {"hours": None, "status": "no resolved checks yet — the "
                "cohort is enrolled and the clock is running"}
    for (t0, s0), (t1, s1) in zip(measured, measured[1:]):
        if s0 >= 0.5 >= s1 and s0 != s1:
            return {"hours": round(t0 + (s0 - 0.5) / (s0 - s1) * (t1 - t0), 2),
                    "interval_hours": [t0, t1],
                    "status": f"linear interpolation between measured {t0}h "
                              f"({s0:.1%}) and {t1}h ({s1:.1%}) survival; "
                              f"checks are at fixed ages, so the interval "
                              f"[{t0}h, {t1}h] is the measurement, the point "
                              f"is a convenience"}
    t, s = measured[-1]
    return {"hours": None, "status": f"not crossed by the last measured age "
            f"({t}h survival {s:.1%}); we do not extrapolate"}


def _groups(rows, field, spec):
    if spec["kind"] == "category":
        names = sorted({r.get(field) or "(unknown)" for r in rows},
                       key=lambda x: -sum(1 for r in rows
                                          if (r.get(field) or "(unknown)") == x))
        return [(n, [r for r in rows if (r.get(field) or "(unknown)") == n])
                for n in names]
    out = [(label, [r for r in rows if r.get(field) is not None
                    and r[field] >= lo and (hi is None or r[field] < hi)])
           for lo, hi, label in spec["buckets"]]
    missing = [r for r in rows if r.get(field) is None]
    return out + ([("(missing)", missing)] if missing else [])


def cohorts(rows):
    return {field: {"label": spec["label"], "rows": [
        {"bucket": label, "pools": len(sub), "curve": kaplan_meier(sub),
         "statuses": {s: sum(1 for r in sub if r["status"] == s)
                      for s in sorted({r["status"] for r in sub})}}
        for label, sub in _groups(rows, field, spec)]}
        for field, spec in DIMENSIONS.items()}


def missingness(rows):
    def share(sub, age):
        checked = [r for r in sub if f"h{age}" in r["checks"]]
        unobs = sum(1 for r in checked
                    if r["checks"][f"h{age}"]["outcome"] == "unobservable")
        return {"checked": len(checked), "unobservable": unobs,
                "share": round(unobs / len(checked), 4) if checked else None}
    return {"overall": {f"h{a}": share(rows, a) for a in CHECK_AGES_HOURS},
            "by_starting_reserve": [
                {"bucket": label, **{f"h{a}": share(sub, a)
                                     for a in CHECK_AGES_HOURS}}
                for label, sub in _groups(rows, "reserve_usd",
                                          DIMENSIONS["reserve_usd"])]}


def _quartiles(values):
    vals = sorted(v for v in values if v is not None)
    if not vals:
        return None
    if len(vals) < 4:
        return {"median": round(statistics.median(vals), 4), "q1": None,
                "q3": None, "n": len(vals)}
    q1, med, q3 = statistics.quantiles(vals, n=4, method="inclusive")
    return {"median": round(med, 4), "q1": round(q1, 4),
            "q3": round(q3, 4), "n": len(vals)}


def medians_by_status(rows):
    fields = ["reserve_usd", "fdv_usd", "exit_impact_500_pct",
              "unique_traders_h1", "volume_h1_usd", "enrollment_age_minutes"]
    out = {}
    for status in ("dead", "migrated_or_withdrawn", "censored_unobservable",
                   "in_follow_up", "survived_all_checks"):
        sub = [r for r in rows if r["status"] == status]
        if sub:
            out[status] = {"n": len(sub),
                           **{f: _quartiles([r.get(f) for r in sub]) for f in fields}}
    return out


def collection_integrity(records):
    """Poll timestamps, gaps and missing run records, derived from the log.

    A poll is any instant that enrolled, checked or recorded a run — not
    only instants with a run record, because a poll that crashed before
    writing one (2026-12-11T11:50Z) still collected data. Gaps over 60
    minutes (cadence is 30) are listed, never smoothed over: cohorts born
    during a gap are permanently missing and are not backfilled.
    """
    stamps = sorted({r.get("ran_at_utc") or r.get("enrolled_at_utc")
                     or r.get("checked_at_utc") for r in records} - {None})
    run_stamps = {r["ran_at_utc"] for r in records if r["type"] == "run"}
    gaps = []
    for a, b in zip(stamps, stamps[1:]):
        minutes = (parse_iso(b) - parse_iso(a)).total_seconds() / 60
        if minutes > 60:
            gaps.append({"after_utc": a, "until_utc": b,
                         "minutes": round(minutes, 1)})
    return {"polls": len(stamps), "poll_timestamps_utc": stamps,
            "polls_missing_run_record": [t for t in stamps
                                         if t not in run_stamps],
            "collection_gaps_over_60min": gaps}


def analyse(rows, records):
    primary = kaplan_meier(rows)
    runs = [r for r in records if r["type"] == "run"]
    integrity = collection_integrity(records)
    return {
        "curve": primary,
        "curve_migration_as_death": kaplan_meier(rows, migration_as_death=True),
        "median_half_life": median_half_life(primary),
        "cohorts": cohorts(rows),
        "missingness": missingness(rows),
        "medians_by_status": medians_by_status(rows),
        "statuses": {s: sum(1 for r in rows if r["status"] == s)
                     for s in sorted({r["status"] for r in rows})},
        "collector": {
            "polls": integrity["polls"],
            "polls_missing_run_record": integrity["polls_missing_run_record"],
            "collection_gaps_over_60min":
                integrity["collection_gaps_over_60min"],
            "first_poll_utc": (integrity["poll_timestamps_utc"][0]
                               if integrity["polls"] else None),
            "last_poll_utc": (integrity["poll_timestamps_utc"][-1]
                              if integrity["polls"] else None),
            # Sum of run records only; a poll missing its run record made
            # calls this total cannot see, so it is labelled recorded.
            "api_calls_total": sum(r["calls"] for r in runs),
            "api_calls_note": "recorded calls (run records only); polls "
                              "listed in polls_missing_run_record made "
                              "additional calls the log cannot count",
            "due_backlog_after_last_poll": runs[-1]["due_backlog_after"] if runs else None,
            "stops": [r["stopped"] for r in runs if r["stopped"]],
            "enrollment_age_minutes": _quartiles(
                [r["enrollment_age_minutes"] for r in rows]),
        },
        "intake_by_day": [
            {"date": day,
             "pools": sum(1 for r in rows if r["pool_created_at_utc"][:10] == day)}
            for day in sorted({r["pool_created_at_utc"][:10] for r in rows})],
    }
