#!/bin/bash
# Build a clean public staging copy and prove it: no internal files, no
# secrets, fresh-clone keyless build/verify/tests. Makes no API calls and
# touches neither the collector nor its lock.
#   bash scripts/stage.sh [destination]     # default ../staging-half-life
set -euo pipefail
cd "$(dirname "$0")/.."
DEST="${1:-../staging-half-life}"
rm -rf "$DEST"
mkdir -p "$DEST"
# Public manifest, explicit. Internal and never staged: SUBMISSION-HALFLIFE.md,
# CHECKPOINT-RUNBOOK.md, VIDEO-FACTS.md, video/, caches, logs.
cp .gitignore .env.example LICENSE PROTOCOL.md README.md DATA-DICTIONARY.md "$DEST/"
cp -r data docs "$DEST/"
mkdir -p "$DEST/halflife" "$DEST/scripts" "$DEST/tests"
cp halflife/*.py "$DEST/halflife/"
cp scripts/refresh.sh scripts/audit.py scripts/final_numbers.py \
   scripts/stage.sh "$DEST/scripts/"
cp tests/*.py "$DEST/tests/"
find "$DEST" -name __pycache__ -type d -prune -exec rm -rf {} +
echo "== manifest =="
(cd "$DEST" && find . -type f | sort)
echo "== secret / internal grep (must be empty) =="
# Key shapes and internal markers; the header NAME in collector code and
# dummy test strings are not secrets and are excluded by shape.
if grep -rInE 'CG-[A-Za-z0-9]{16,}|x-cg-pro-api-key[^a-z]{1,4}[A-Za-z0-9_-]{16,}|(api[_-]?key|secret|password|token)[[:space:]]*=[[:space:]]*["'"'"'][A-Za-z0-9_-]{16,}|BEGIN [A-Z ]*PRIVATE KEY' \
     "$DEST" --exclude-dir=__pycache__ --exclude=stage.sh; then
  echo "FAIL: secret-shaped or internal text in staging" >&2; exit 1
fi
for f in SUBMISSION-HALFLIFE.md CHECKPOINT-RUNBOOK.md VIDEO-FACTS.md; do
  [ ! -e "$DEST/$f" ] || { echo "FAIL: internal $f staged" >&2; exit 1; }
done
echo "(clean, internal files absent)"
echo "== fresh-clone keyless proof =="
(cd "$DEST" && env -u COINGECKO_API_KEY -u HALF_LIFE_TRANSPORT_CMD \
   python3 -m halflife build && \
   env -u COINGECKO_API_KEY -u HALF_LIFE_TRANSPORT_CMD python3 -m halflife verify && \
   env -u COINGECKO_API_KEY -u HALF_LIFE_TRANSPORT_CMD \
   python3 -m unittest discover -s tests 2>&1 | tail -3)
echo "STAGING OK: $DEST"
