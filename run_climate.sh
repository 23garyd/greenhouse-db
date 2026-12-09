#!/usr/bin/env bash
# Runs the Dracula climate-exposure analysis (public data only; about 15 minutes).
# Needs WCVP and the region boundaries from get_external_data.sh.
#   bash run_climate.sh                           # whole genus
#   bash run_climate.sh --species-file names.txt  # only the species listed
set -euo pipefail
cd "$(dirname "$0")/climate"
python 01_get_occurrences.py "$@"
python 02_clean_occurrences.py
python 03_get_climate.py
python 04_exposure.py
