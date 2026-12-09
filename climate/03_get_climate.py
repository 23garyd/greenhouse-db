"""
Step 3: Read CHELSA climate values at every cleaned locality, and a coarse grid for the map.

Reads:  data/occurrences_clean.csv, CHELSA v2.1 GeoTIFFs over HTTP (nothing downloaded in full)
Writes: data/climate_at_points.csv   one row per locality x variable x period/model/scenario
        data/grid_bio5.nc            0.1-degree grid of warmest-month max temperature, for the map

Each CHELSA file covers the whole world at ~1 km (43200 x 20880 pixels, ~1 GB).
GDAL's /vsicurl/ reads them remotely with HTTP range requests, so only the rows
that contain a locality are fetched: a few MB per file instead of a few GB.

Units (CHELSA v2.1 stores scaled integers): temperature = value * 0.1 - 273.15 (degrees C),
precipitation = value * 0.1 (mm per year).
"""
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import rasterio
import xarray as xr
from rasterio.windows import Window

from common import DATA, MODELS, SCENARIOS, VARIABLES, chelsa_url

os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
os.environ.setdefault("GDAL_HTTP_MULTIRANGE", "YES")
os.environ.setdefault("GDAL_HTTP_MERGE_CONSECUTIVE_RANGES", "YES")
os.environ.setdefault("VSI_CACHE", "TRUE")

# Map extent: wide enough that the website globe never shows an edge
GRID = dict(west=-104.0, east=-54.0, south=-22.0, north=26.0, step=0.1)


def runs():
    yield dict(period="1981-2010", model="baseline", scenario="baseline")
    for ssp in SCENARIOS:
        for m in MODELS:
            yield dict(period="2041-2070", model=m, scenario=ssp)


def to_units(var, raw):
    raw = np.asarray(raw, dtype="float64")
    return raw * 0.1 if var == "bio12" else raw * 0.1 - 273.15


def sample_points(job):
    var, run, lon, lat = job
    url = chelsa_url(var, None if run["model"] == "baseline" else run["model"], run["scenario"])
    with rasterio.open("/vsicurl/" + url) as src:
        vals = np.array([v[0] for v in src.sample(zip(lon, lat))], dtype="float64")
        if src.nodata is not None:
            vals[vals == src.nodata] = np.nan
    print(f"  {var} {run['model']} {run['scenario']}", flush=True)
    return var, run, to_units(var, vals)


def read_grid(run):
    """Every 12th row and column (0.1 degrees) of bio5 over the map extent."""
    url = chelsa_url("bio5", None if run["model"] == "baseline" else run["model"], run["scenario"])
    with rasterio.open("/vsicurl/" + url) as src:
        r0, c0 = src.index(GRID["west"], GRID["north"])
        r1, c1 = src.index(GRID["east"], GRID["south"])
        k = round(GRID["step"] * 120)
        rows = range(r0, r1, k)
        out = np.stack([src.read(1, window=Window(c0, r, c1 - c0, 1))[0, ::k] for r in rows])
        xs = [src.xy(r0, c)[0] for c in range(c0, c1, k)]
        ys = [src.xy(r, c0)[1] for r in rows]
        nodata = src.nodata
    out = to_units("bio5", out)
    if nodata is not None:
        out[np.asarray(out) == to_units("bio5", nodata)] = np.nan
    print(f"  grid bio5 {run['model']} {run['scenario']}", flush=True)
    return run, xs, ys, out


def main():
    occ = pd.read_csv(DATA / "occurrences_clean.csv")
    lon, lat = occ["decimalLongitude"].to_numpy(), occ["decimalLatitude"].to_numpy()
    jobs = [(v, r, lon, lat) for v in VARIABLES for r in runs()]
    print(f"Sampling {len(occ)} localities in {len(jobs)} CHELSA files...")
    frames = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        for var, run, vals in ex.map(sample_points, jobs):
            frames.append(pd.DataFrame({"key": occ["key"], "species": occ["species"], "variable": var,
                                        **run, "value": vals}))
    pts = pd.concat(frames, ignore_index=True)
    pts.to_csv(DATA / "climate_at_points.csv", index=False)
    print(f"-> {DATA / 'climate_at_points.csv'} ({pts['value'].isna().sum()} missing values)")

    print("Reading the 0.1-degree map grid...")
    with ThreadPoolExecutor(max_workers=6) as ex:
        grids = list(ex.map(read_grid, list(runs())))
    _, xs, ys, _ = grids[0]
    labels = [f"{r['model']}|{r['scenario']}" for r, *_ in grids]
    da = xr.DataArray(np.stack([g[3] for g in grids]), dims=("run", "y", "x"),
                      coords={"run": labels, "y": ys, "x": xs}, name="bio5",
                      attrs={"units": "degC", "long_name": "max temperature of warmest month"})
    da.to_netcdf(DATA / "grid_bio5.nc")
    print(f"-> {DATA / 'grid_bio5.nc'} {da.shape}")


if __name__ == "__main__":
    main()
