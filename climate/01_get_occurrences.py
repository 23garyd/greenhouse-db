"""
Step 1: Download wild occurrence records for the genus Dracula from GBIF.

Writes: data/occurrences_raw.csv   every georeferenced record, before cleaning

Uses the public GBIF occurrence search API (no account needed). Records of
cultivated plants (LIVING_SPECIMEN, i.e. botanic gardens) and fossils are
excluded here, because they say nothing about the climate a species lives in
in the wild.

Optional: --species-file names.txt restricts the analysis to the species listed
there (one name per line), e.g. the species a particular collection holds.
"""
import argparse
import time

import pandas as pd
import requests

from common import DATA, FAMILY, GENUS

API = "https://api.gbif.org/v1"
BASIS = ["PRESERVED_SPECIMEN", "HUMAN_OBSERVATION", "MATERIAL_SAMPLE", "OCCURRENCE",
         "MACHINE_OBSERVATION", "OBSERVATION"]
FIELDS = ["key", "species", "speciesKey", "acceptedScientificName", "taxonRank", "basisOfRecord",
          "decimalLatitude", "decimalLongitude", "coordinateUncertaintyInMeters", "countryCode",
          "year", "institutionCode", "datasetKey", "establishmentMeans", "informationWithheld",
          "dataGeneralizations", "issues"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--species-file", help="text file, one species name per line")
    args = ap.parse_args()

    genus = requests.get(f"{API}/species/match", params={
        "name": GENUS, "rank": "GENUS", "family": FAMILY, "kingdom": "Plantae"}, timeout=60).json()
    key = genus["usageKey"]
    print(f"GBIF taxon key for {genus['scientificName']}: {key}")

    rows, offset = [], 0
    while True:
        r = requests.get(f"{API}/occurrence/search", params={
            "taxonKey": key, "hasCoordinate": "true", "hasGeospatialIssue": "false",
            "occurrenceStatus": "PRESENT", "basisOfRecord": BASIS,
            "limit": 300, "offset": offset}, timeout=120)
        r.raise_for_status()
        page = r.json()
        for o in page["results"]:
            rec = {f: o.get(f) for f in FIELDS}
            rec["issues"] = ";".join(o.get("issues") or [])
            rows.append(rec)
        offset += 300
        if page["endOfRecords"]:
            break
        time.sleep(0.3)

    df = pd.DataFrame(rows, columns=FIELDS)
    if args.species_file:
        wanted = {line.strip() for line in open(args.species_file) if line.strip()}
        df = df[df["species"].isin(wanted)]
        print(f"Kept records for {df['species'].nunique()} of {len(wanted)} listed species")
    DATA.mkdir(parents=True, exist_ok=True)
    df.to_csv(DATA / "occurrences_raw.csv", index=False)
    (DATA / "download_info.txt").write_text(
        f"GBIF occurrence search, taxonKey={key}, downloaded {pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M} UTC, "
        f"{len(df)} records\n")
    print(f"{len(df)} records, {df['species'].nunique()} species -> {DATA / 'occurrences_raw.csv'}")
    print(df["basisOfRecord"].value_counts().to_string())


if __name__ == "__main__":
    main()
