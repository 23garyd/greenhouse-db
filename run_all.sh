#!/usr/bin/env bash
# Runs the whole pipeline. Step 4 (Red List) needs IUCN_API_KEY in .env and
# internet; it is skipped if there's no .env.
set -euo pipefail
python pipeline/01_clean.py
python pipeline/02_build_db.py "$@"
python pipeline/03_match_wcvp.py
if [ -f .env ]; then python pipeline/04_redlist.py; else echo "No .env: skipping Red List step."; fi
python pipeline/05_make_map.py
