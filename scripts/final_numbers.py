#!/usr/bin/env python3
"""Print every publishable number from docs/data.json — never hand-type them.

    python3 scripts/final_numbers.py              # Markdown block to stdout
    python3 scripts/final_numbers.py --inject README.md [internal-submission-text.md]

--inject replaces the text between <!-- NUMBERS:START --> and
<!-- NUMBERS:END --> in each file with the block generated from the current
docs/data.json, so README, submission text and site cannot drift apart.
Run `python3 -m halflife build` first; this script makes no API calls and
invents nothing: ages with no risk set are printed as no risk set.
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def pct(x):
    return "—" if x is None else f"{x:.1%}"


def curve_table(points):
    lines = ["| Age | At risk | Dead | Migrated/withdrawn | Unobservable | "
             "Not yet due/unchecked | Hazard | Survival (95% CI) |",
             "|---|---|---|---|---|---|---|---|"]
    for p in points:
        survival = ("no resolved risk set yet" if p["survival"] is None else
                    f"{pct(p['survival'])} ({pct(p['survival_ci95'][0])}–"
                    f"{pct(p['survival_ci95'][1])})"
                    + (" ⚠ small risk set" if p["small_risk_set"] else ""))
        lines.append(
            f"| {p['age_hours']}h | {p['at_risk']} | {p['deaths']} | "
            f"{p['migrated_or_withdrawn']} | {p['unobservable']} | "
            f"{p['not_yet_due_or_unchecked']} | {pct(p['hazard'])} | "
            f"{survival} |")
    return lines


def block(d):
    s, c, hl = d["sample"], d["collector"], d["median_half_life"]
    age = c["enrollment_age_minutes"] or {}
    gaps = "; ".join(
        f"{g['after_utc'][:16]}Z → {g['until_utc'][:16]}Z ({g['minutes']} min)"
        for g in c.get("collection_gaps_over_60min", [])) or "none"
    lines = [
        f"**Snapshot {d['data_as_of_utc']}** — {s['pools']} newborn pools "
        f"enrolled, births {s['first_birth_utc']} → {s['last_birth_utc']}, "
        f"median age at enrollment {age.get('median')} minutes "
        f"(n={age.get('n')}), {c['polls']} collector polls, "
        f"{c['api_calls_total']} recorded CoinGecko calls "
        f"({c.get('api_calls_note', 'run records only')}). "
        f"Statuses: " + ", ".join(f"{k} {v}" for k, v in
                                  sorted(d["statuses"].items())) + ".",
        "",
        f"Collection gaps over 60 minutes, derived from the log: {gaps}. "
        f"Cohorts born inside a gap are permanently missing — not backfilled, "
        f"not imputed. Polls that collected data but left no run record: "
        + (", ".join(t[:16] + "Z" for t in
                     c.get("polls_missing_run_record", [])) or "none")
        + f". Due-check backlog after the last recorded poll: "
          f"{c['due_backlog_after_last_poll']}.",
        "",
        "Kaplan–Meier, primary curve (migration censored):",
        "",
    ]
    lines += curve_table(d["curve"])
    lines += ["", "Sensitivity curve (migration counted as death; its Dead column "
        "therefore includes the Migrated/withdrawn column):", ""]
    lines += curve_table(d["curve_migration_as_death"])
    lines += [
        "",
        "Median half-life: " + (f"**≈{hl['hours']}h** — {hl['status']}."
                                if hl["hours"] else
                                f"not quoted — {hl['status']}."),
        "",
        "Unobservable share of checks, by starting reserve: " + "; ".join(
            f"{r['bucket']} " + ", ".join(
                f"{a}h {r[f'h{a}']['unobservable']}/{r[f'h{a}']['checked']}"
                for a in s["check_ages_hours"] if r[f"h{a}"]["checked"])
            for r in d["missingness"]["by_starting_reserve"]
            if any(r[f"h{a}"]["checked"] for a in s["check_ages_hours"])) + ".",
        "",
        "Daily reports in this snapshot: "
        + (", ".join(f"{r['date']} ({r['pools']} births)"
                     for r in d["reports"]) or "none yet")
        + f". Dataset: `docs/{d['downloads']['csv']}` + `docs/{d['downloads']['json']}`.",
    ]
    return "\n".join(lines)


def main(argv):
    with open(os.path.join(ROOT, "docs", "data.json"), encoding="utf-8") as fh:
        text = block(json.load(fh))
    if argv[:1] != ["--inject"]:
        print(text)
        return 0
    for name in argv[1:]:
        path = name if os.path.isabs(name) else os.path.join(ROOT, name)
        with open(path, encoding="utf-8") as fh:
            body = fh.read()
        new, n = re.subn(r"(<!-- NUMBERS:START -->).*?(<!-- NUMBERS:END -->)",
                         lambda m: m.group(1) + "\n" + text + "\n" + m.group(2), body,
                         flags=re.S)
        if n != 1:
            print(f"FAIL {name}: {n} NUMBERS markers, expected 1",
                  file=sys.stderr)
            return 1
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(new)
        print(f"injected snapshot numbers into {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
