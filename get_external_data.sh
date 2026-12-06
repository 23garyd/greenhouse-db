#!/usr/bin/env bash
# Downloads the two public reference datasets the pipeline needs (~90 MB download,
# ~440 MB unzipped). Run once from the project folder: bash get_external_data.sh
set -euo pipefail
mkdir -p data/external/wcvp data/external/wgsrpd

echo "Downloading WCVP (World Checklist of Vascular Plants) from Kew..."
curl -L --fail -o data/external/wcvp/wcvp.zip \
  https://sftp.kew.org/pub/data-repositories/WCVP/wcvp.zip
unzip -o -q data/external/wcvp/wcvp.zip -d data/external/wcvp
rm -f data/external/wcvp/wcvp.zip || true

echo "Downloading WGSRPD level-3 botanical country boundaries from TDWG..."
curl -L --fail -o data/external/wgsrpd/level3.geojson \
  https://raw.githubusercontent.com/tdwg/wgsrpd/master/geojson/level3.geojson

echo "Done."
