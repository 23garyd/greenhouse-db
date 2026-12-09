"""
Builds the data files the website (docs/) reads.

    python site/build_data.py

Reads:  sample/greenhouse.sqlite            (run_sample.sh builds it; synthetic data only)
        data/external/wgsrpd/level3.geojson (TDWG regions)
        climate/results/*.csv, climate/data/occurrences_clean.csv, climate/data/grid_bio5.nc
Writes: docs/data/regions.geojson     simplified regions with species counts
        docs/data/region_species.json species native to each region
        docs/data/dracula.json        species metrics + localities (rounded to 0.1 degree)
        docs/data/warming_ssp126.png, warming_ssp585.png   warmest-month warming, land only

Never reads the real collection: the site only ever shows the synthetic sample.
The climate part is skipped (existing files kept) if the climate analysis hasn't been run.
"""
import json
import re
import sqlite3
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from PIL import Image
from rasterio.features import rasterize
from rasterio.transform import from_origin

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "data"
SAMPLE_DB = ROOT / "sample" / "greenhouse.sqlite"
REGIONS = ROOT / "data" / "external" / "wgsrpd" / "level3.geojson"
CLIMATE = ROOT / "climate"
WARM = ["#F6E7C8", "#F2CF94", "#EDB062", "#E08A3C", "#C9652A", "#9E4721"]
WARM_EDGES = [1.5, 2.0, 2.5, 3.0, 3.5]


def origins(regions):
    con = sqlite3.connect(SAMPLE_DB)
    rows = pd.read_sql("""
        SELECT DISTINCT n.area_code_l3 AS code, t.accepted_species AS sp, t.accepted_family AS fam,
               CASE WHEN t.family_listed = 'Orchidaceae' THEN 1 ELSE 0 END AS orchid
        FROM taxon_native_areas n JOIN taxa t USING (taxon_id)
        WHERE t.accepted_species IS NOT NULL""", con)
    by_code = {c: g.sort_values("sp")[["sp", "fam", "orchid"]].values.tolist() for c, g in rows.groupby("code")}
    counts = rows.groupby("code").agg(n_all=("sp", "nunique"), n_orchid=("orchid", "sum"))
    counts["n_other"] = counts["n_all"] - counts["n_orchid"]
    r = regions.rename(columns={"LEVEL3_COD": "code", "LEVEL3_NAM": "name"})[["code", "name", "geometry"]]
    r = r.join(counts, on="code").fillna({"n_all": 0, "n_orchid": 0, "n_other": 0})
    for c in ["n_all", "n_orchid", "n_other"]:
        r[c] = r[c].astype(int)
    r["geometry"] = r.geometry.simplify(0.05, preserve_topology=True)
    # Two decimals (~1 km) is plenty for a world map and cuts the file to a fraction
    gj = re.sub(r"(-?\d+\.\d{2})\d+", r"\1", r.to_json(drop_id=True).replace(", ", ","))
    (OUT / "regions.geojson").write_text(gj)
    (OUT / "region_species.json").write_text(json.dumps(by_code, separators=(",", ":")))
    print(f"regions: {len(r)}, with species: {(r.n_all > 0).sum()}; species: {rows.sp.nunique()}")


def climate(regions):
    occ_f = CLIMATE / "data" / "occurrences_clean.csv"
    grid_f = CLIMATE / "data" / "grid_bio5.nc"
    if not occ_f.exists() or not grid_f.exists():
        print("Climate analysis not run: keeping existing Dracula files.")
        return
    import xarray as xr
    ex = pd.read_csv(CLIMATE / "results" / "species_exposure.csv")
    env = pd.read_csv(CLIMATE / "results" / "envelope_exposure.csv")
    summ = pd.read_csv(CLIMATE / "results" / "genus_summary.csv")
    occ = pd.read_csv(occ_f)
    # Rounded to 0.1 degree (~11 km) so the public map doesn't pinpoint rare orchids
    occ["lon"], occ["lat"] = occ.decimalLongitude.round(1), occ.decimalLatitude.round(1)
    pts = occ.drop_duplicates(["species", "lon", "lat"])
    species = {}
    for sp, g in ex.groupby("species"):
        rec = {"n": int(g.localities.iloc[0]),
               "countries": sorted(occ.loc[occ.species == sp, "countryCode"].dropna().unique().tolist())}
        for _, s in g.iterrows():
            e = env[(env.species == sp) & (env.scenario == s.scenario)]
            rec[s.scenario] = {
                "warm": round(float(s.warming_bio5_C_median), 1),
                "warmLo": round(float(s.warming_bio5_C_low), 1), "warmHi": round(float(s.warming_bio5_C_high), 1),
                "limit": round(100 * float(s.share_past_heat_limit_median)),
                "limitToday": round(100 * float(s.share_past_heat_limit_today)),
                "env": None if e.empty else round(100 * float(e["median"].iloc[0])),
                "envLo": None if e.empty else round(100 * float(e["low"].iloc[0])),
                "envHi": None if e.empty else round(100 * float(e["high"].iloc[0]))}
        species[sp] = rec
    genus = {}
    for _, s in summ.iterrows():
        key = "ssp126" if s.scenario.startswith("SSP1") else "ssp585"
        genus[key] = {"warm": float(s.warming_warmest_month_C_median),
                      "limit": round(float(s.localities_past_heat_limit_pct_median)),
                      "range": s.localities_past_heat_limit_pct_range}
    out = {"species": species, "genus": genus,
           "points": [[sp, lon, lat] for sp, lon, lat in pts[["species", "lon", "lat"]].itertuples(index=False)]}
    (OUT / "dracula.json").write_text(json.dumps(out, separators=(",", ":")))

    grid = xr.open_dataarray(grid_f)
    now = grid.sel(run="baseline|baseline")
    xs, ys = grid.x.values, grid.y.values
    step = float(xs[1] - xs[0])
    T = from_origin(xs[0] - step / 2, ys[0] + step / 2, step, step)
    land = rasterize(((g, 1) for g in regions.geometry), out_shape=(len(ys), len(xs)), transform=T, fill=0, dtype="uint8")
    rgb = np.array([[int(h[i:i + 2], 16) for i in (1, 3, 5)] for h in WARM], dtype="uint8")
    for ssp in ["ssp126", "ssp585"]:
        d = (grid.sel(run=[r for r in grid.run.values if r.endswith(ssp)]) - now).median("run").values
        idx = np.digitize(np.nan_to_num(d, nan=-9), WARM_EDGES)
        img = np.zeros(d.shape + (4,), dtype="uint8")
        img[..., :3] = rgb[idx]
        img[..., 3] = np.where((land == 1) & ~np.isnan(d), 235, 0)
        Image.fromarray(img, "RGBA").save(OUT / f"warming_{ssp}.png", optimize=True)
    bounds = [float(xs[0] - step / 2), float(ys[-1] - step / 2), float(xs[-1] + step / 2), float(ys[0] + step / 2)]
    out["bounds"] = bounds
    (OUT / "dracula.json").write_text(json.dumps(out, separators=(",", ":")))
    print(f"dracula: {len(species)} species, {len(out['points'])} rounded localities, bounds {bounds}")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    regions = gpd.read_file(REGIONS)
    origins(regions)
    climate(regions)


if __name__ == "__main__":
    main()
