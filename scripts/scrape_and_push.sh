#!/usr/bin/env bash
# Runs the scraper, then commits/pushes data/prices.json to the public site repo.
set -euo pipefail
cd "$(dirname "$0")/.."

source .venv/bin/activate
python -m backend.run_scraper

SITE=$(python -c "import json; print(json.load(open('config.json'))['site_repo'])")
cd "$SITE"

if ! git diff --quiet data/prices.json 2>/dev/null; then
  git add data/prices.json
  git commit -m "prices: $(date -u +%FT%TZ)"
  git push
  echo "pushed updated prices.json"
else
  echo "prices.json unchanged, skipping push"
fi
