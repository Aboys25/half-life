#!/bin/bash
# One-command finalisation refresh: rebuild everything published from the
# cohort log, verify chain + curve, inject the generated numbers into the
# README (and the internal submission text when present), audit the
# checkpoint gate, run tests. Makes NO API calls; collection is the
# scheduled collector's job and its lock is respected by not touching it.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m halflife build
python3 -m halflife verify
if [ -f SUBMISSION-HALFLIFE.md ]; then
  python3 scripts/final_numbers.py --inject README.md SUBMISSION-HALFLIFE.md
else
  python3 scripts/final_numbers.py --inject README.md
fi
python3 scripts/audit.py
python3 -m unittest discover -s tests 2>&1 | tail -3
python3 -m halflife status
