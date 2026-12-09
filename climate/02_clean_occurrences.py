"""
Step 2: Clean the GBIF records and thin them to one record per species per climate cell.

Reads:  data/occurrences_raw.csv
        ../data/external/wcvp/wcvp_names.csv, wcvp_distribution.csv   (Kew WCVP)
        ../data/external/wgsrpd/level3.geojson                          (TDWG regions)
Writes: data/occurrences_clean.csv   one row per species per ~1 km cell
        results/cleaning_log.csv     how many records each filter removed

Filters, in order (each one is counted in the log):
  1. no species name          records identified only to genus
  2. blurred coordinates      uncertainty over 5 km. iNaturalist blurs threatened
                              species by ~31 km on purpose; in the Andes that can
                              move a point from cloud forest to paramo or lowland,
                              so its climate value would be meaningless
  3. imprecise coordinates    no stated uncertainty and fewer than 2 decimal places
                              (coarser than ~1 km, typical of country or town centroids)
  4. outside native range     the point falls in a TDWG region where WCVP does not
                              list the species as native (cultivated plants, typos,
                              swapped coordinates). Done as a spatial join.
  5. thinning                 keep one record per species per CHELSA 30-arc-second cell,
                              so heavily collected sites don't count many times
"""
import csv

import geopandas as gpd
import numpy as np
import pandas as pd

from common import DATA, GENUS, HERE, RESULTS

EXTERNAL = HERE.parent / "data" / "external"
MAX_UNCERTAINTY_M = 5000
CELL = 1 / 120  # CHELSA grid: 30 arc-seconds


def decimals(x):
    s = repr(float(x))
    return len(s.split(".")[1].rstrip("0")) if "." in s else 0


def wcvp_native_areas():
    """Native TDWG level-3 areas for every Dracula name in WCVP, keyed by name."""
    names = pd.read_csv(EXTERNAL / "wcvp" / "wcvp_names.csv", sep="|", dtype=str,
                        quoting=csv.QUOTE_NONE, keep_default_na=False,
                        usecols=["plant_name_id", "genus", "taxon_rank", "taxon_name",
                                 "taxon_status", "accepted_plant_name_id"])
    names = names[names["genus"] == GENUS]
    dist = pd.read_csv(EXTERNAL / "wcvp" / "wcvp_distribution.csv", sep="|", dtype=str,
                       keep_default_na=False)
    dist = dist[(dist["introduced"] == "0") & (dist["location_doubtful"] == "0")
                & dist["plant_name_id"].isin(set(names["accepted_plant_name_id"]))]
    areas = dist.groupby("plant_name_id")["area_code_l3"].apply(set).to_dict()
    sp = names[names["taxon_rank"] == "Species"]
    by_name = {n: areas.get(a, set()) for n, a in zip(sp["taxon_name"], sp["accepted_plant_name_id"])}
    accepted = dict(zip(sp["taxon_name"], sp["taxon_status"]))
    genus_areas = set().union(*areas.values())
    return by_name, accepted, genus_areas


def main():
    raw = pd.read_csv(DATA / "occurrences_raw.csv")
    log = [("downloaded (wild records with coordinates)", len(raw), raw["species"].nunique())]
    d = raw.copy()

    def step(label, keep):
        nonlocal d
        d = d[keep].copy()
        log.append((label, len(d), d["species"].nunique()))

    step("has a species name", d["species"].notna())
    unc = d["coordinateUncertaintyInMeters"]
    step(f"coordinates not blurred (uncertainty <= {MAX_UNCERTAINTY_M / 1000:g} km)",
         unc.isna() | (unc <= MAX_UNCERTAINTY_M))
    prec = np.minimum(d["decimalLatitude"].map(decimals), d["decimalLongitude"].map(decimals))
    step("coordinates precise (stated uncertainty, or >= 2 decimals)", unc.loc[d.index].notna() | (prec >= 2))

    # Spatial join: which TDWG botanical country is each point in?
    regions = gpd.read_file(EXTERNAL / "wgsrpd" / "level3.geojson")[["LEVEL3_COD", "geometry"]]
    pts = gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d["decimalLongitude"], d["decimalLatitude"]),
                           crs="EPSG:4326")
    pts = gpd.sjoin(pts, regions, how="left", predicate="within").drop(columns="index_right")
    pts = pts[~pts.index.duplicated()]
    by_name, status, genus_areas = wcvp_native_areas()

    def in_native_range(r):
        areas = by_name.get(r["species"]) or genus_areas  # name not in WCVP: use the genus range
        return r["LEVEL3_COD"] in areas

    pts["wcvp_name_found"] = pts["species"].isin(by_name)
    ok = pts.apply(in_native_range, axis=1)
    d = pd.DataFrame(pts[ok].drop(columns="geometry"))
    log.append(("inside the species' WCVP native range (spatial join)", len(d), d["species"].nunique()))

    d["cell_x"] = np.floor((d["decimalLongitude"] + 180) / CELL).astype(int)
    d["cell_y"] = np.floor((90 - d["decimalLatitude"]) / CELL).astype(int)
    d = d.sort_values(["coordinateUncertaintyInMeters", "year"], ascending=[True, False],
                      na_position="last").drop_duplicates(["species", "cell_x", "cell_y"])
    log.append(("thinned: one per species per ~1 km cell", len(d), d["species"].nunique()))

    d["region_l3"] = d.pop("LEVEL3_COD")
    keep = ["key", "species", "decimalLatitude", "decimalLongitude", "coordinateUncertaintyInMeters",
            "basisOfRecord", "countryCode", "region_l3", "year", "datasetKey", "wcvp_name_found"]
    d[keep].sort_values(["species", "decimalLatitude"]).to_csv(DATA / "occurrences_clean.csv", index=False)

    RESULTS.mkdir(parents=True, exist_ok=True)
    out = pd.DataFrame(log, columns=["step", "records_left", "species_left"])
    out.to_csv(RESULTS / "cleaning_log.csv", index=False)
    print(out.to_string(index=False))
    n = d.groupby("species").size()
    print(f"\nLocalities per species: median {n.median():.0f}; "
          f">=10: {(n >= 10).sum()} species, 5-9: {((n >= 5) & (n < 10)).sum()}, <5: {(n < 5).sum()}")
    missing = sorted(set(raw["species"].dropna()) - set(by_name))
    if missing:
        print(f"GBIF names not found in WCVP (genus range used instead): {', '.join(missing)}")


if __name__ == "__main__":
    main()
