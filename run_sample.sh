#!/usr/bin/env bash
# Runs the whole pipeline on synthetic sample data (no private collection data needed)
# and rebuilds the website's data files in docs/data/.
#   bash get_external_data.sh   # once: downloads WCVP + region boundaries
#   bash run_sample.sh
set -euo pipefail
cd "$(dirname "$0")"
python sample/make_sample_data.py
GREENHOUSE_DATA=sample GREENHOUSE_PUBLIC_DEMO=1 bash run_all.sh --force
python site/build_data.py
echo "Website: docs/index.html (preview with: python -m http.server -d docs 8000)"
