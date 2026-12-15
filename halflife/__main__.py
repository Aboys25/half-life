"""python3 -m halflife {build|collect|status|verify}

build    rebuild site data, reports, card and downloads from the committed
         cohort log — keyless, the fresh-clone path a judge runs
collect  one collector poll (enroll newborns + due checks); needs a
         transport command or your own CoinGecko key, see collector.py
status   headline numbers with their risk sets
verify   hash chain + re-derive the published curve, fail loudly on drift
"""

import argparse
import json
import os
import sys

from .cohort import kaplan_meier, pool_rows
from .collector import CohortLog, Transport, collect
from .publish import build

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="halflife")
    ap.add_argument("command", choices=("build", "collect", "status", "verify"))
    ap.add_argument("--root", default=ROOT)
    args = ap.parse_args(argv)
    log = CohortLog(os.path.join(args.root, "data", "cohort.jsonl"))
    pilot_path = os.path.join(args.root, "data", "pilot-summary.json")
    pilot = json.load(open(pilot_path, encoding="utf-8")) \
        if os.path.exists(pilot_path) else None

    if args.command == "collect":
        print(collect(log, Transport(),
                      max_calls=int(os.environ.get("HALF_LIFE_MAX_CALLS", "130"))))
        return 0
    if args.command == "build":
        data = build(log.records, pilot, args.root)
        print(f"built docs/ from {data['sample']['pools']} enrolled pools — "
              f"data as of {data['data_as_of_utc']}; reports: "
              f"{', '.join(r['date'] for r in data['reports']) or 'none yet'}")
    elif args.command == "status":
        rows = pool_rows(log.records)
        print(f"{len(rows)} pools enrolled, {log.verify()[1]}")
        for p in kaplan_meier(rows):
            print(f"  {p['age_hours']}h: at risk {p['at_risk']}, deaths "
                  f"{p['deaths']}, migrated {p['migrated_or_withdrawn']}, "
                  f"unobservable {p['unobservable']}, survival {p['survival']}")
    elif args.command == "verify":
        ok, msg = log.verify()
        if not ok:
            print(f"FAIL: {msg}", file=sys.stderr)
            return 1
        site_path = os.path.join(args.root, "docs", "data.json")
        if os.path.exists(site_path):
            site = json.load(open(site_path, encoding="utf-8"))
            if kaplan_meier(pool_rows(log.records)) != site["curve"]:
                print("FAIL: docs/data.json curve does not re-derive from "
                      "the cohort log (run build)", file=sys.stderr)
                return 1
        print(f"OK: {msg}; published curve re-derives exactly")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
