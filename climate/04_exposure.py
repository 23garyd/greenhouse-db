"""
Step 4: How exposed is each Dracula species to mid-century climate change?

Reads:  data/occurrences_clean.csv, data/climate_at_points.csv, data/grid_bio5.nc
Writes: results/species_exposure.csv    every species with at least one clean locality
        results/envelope_exposure.csv   species with >= 5 localities (own-envelope test)
        results/genus_summary.csv       headline numbers per scenario
        figures/map_warming.png, figures/species_envelope.png, figures/data_gap.png

Two measures, because most species have very few usable records:

1. Genus heat limit (works for every species, even with one locality).
   The limit is the 95th percentile of today's warmest-month maximum temperature
   (bio5) across all clean Dracula localities: only 5% of known sites are hotter
   today. For each species we report the share of its localities that are
   projected to pass that limit by 2041-2070.

2. Own temperature envelope (only species with >= 5 localities).
   A species' envelope is the min-max range of bio1 and bio5 across its own
   localities today. We report the share of its localities whose future
   temperature falls outside that range. With 5-20 points the envelope is a rough
   proxy for the species' tolerance, not a niche model.

   Precipitation (bio12) is reported separately, not in the envelope. The five
   models disagree on whether these sites get wetter or drier, and a rainfall range
   built from a handful of points is so narrow that any change in either direction
   pushes points "outside". Including it made results jump around between
   scenarios (more exposure under low emissions than high), which is noise, not
   signal. Instead we report how many of the 5 models project wetter conditions.

Every number is computed separately for each of the 5 climate models; we report
the median across models and the min-max range as model uncertainty.
"""
import geopandas as gpd
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import xarray as xr
from matplotlib.colors import BoundaryNorm, ListedColormap

from common import DATA, FIGURES, HERE, RESULTS, SCENARIOS

matplotlib.use("Agg")
MIN_ENVELOPE_N = 5
INK, MUTED, GRID_INK = "#191919", "#666666", "#d9d9d9"
SCEN_COLOR = {"ssp126": "#257de0", "ssp585": "#f47230"}   # categorical slots 1 and 2
WARM_RAMP = ["#fde4d3", "#f9c3a0", "#f6a06e", "#f47230", "#d4561a", "#a8400f", "#7a2c08"]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID_INK,
                     "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED,
                     "axes.spines.top": False, "axes.spines.right": False})


def summarize(df, value, by):
    """Median across models, with the min-max range."""
    g = df.groupby(by)[value]
    return pd.DataFrame({"median": g.median(), "low": g.min(), "high": g.max()})


def main():
    occ = pd.read_csv(DATA / "occurrences_clean.csv")
    pts = pd.read_csv(DATA / "climate_at_points.csv")
    wide = pts.pivot_table(index=["key", "species", "model", "scenario"], columns="variable",
                           values="value").reset_index()
    base = wide[wide["model"] == "baseline"].drop(columns=["model", "scenario"]).set_index("key")
    fut = wide[wide["model"] != "baseline"].join(base, on="key", rsuffix="_now", lsuffix="")
    fut = fut.rename(columns={"species": "species"}).drop(columns="species_now", errors="ignore")
    for v in ["bio1", "bio5"]:
        fut[f"d_{v}"] = fut[v] - fut[f"{v}_now"]
    fut["d_bio12_pct"] = 100 * (fut["bio12"] - fut["bio12_now"]) / fut["bio12_now"]

    # 1. Genus heat limit
    limit = float(np.percentile(base["bio5"], 95))
    fut["past_limit"] = fut["bio5"] > limit
    n_loc = occ.groupby("species").size().rename("localities")
    per_model = fut.groupby(["species", "scenario", "model"]).agg(
        share_past_limit=("past_limit", "mean"), d_bio1=("d_bio1", "median"),
        d_bio5=("d_bio5", "median"), d_bio12_pct=("d_bio12_pct", "median")).reset_index()
    rows = []
    for (sp, ssp), g in per_model.groupby(["species", "scenario"]):
        rows.append({"species": sp, "scenario": ssp,
                     "share_past_heat_limit_median": g["share_past_limit"].median(),
                     "share_past_heat_limit_low": g["share_past_limit"].min(),
                     "share_past_heat_limit_high": g["share_past_limit"].max(),
                     "warming_bio1_C_median": g["d_bio1"].median(),
                     "warming_bio5_C_median": g["d_bio5"].median(),
                     "warming_bio5_C_low": g["d_bio5"].min(), "warming_bio5_C_high": g["d_bio5"].max(),
                     "precip_change_pct_median": g["d_bio12_pct"].median(),
                     "models_projecting_wetter": int((g["d_bio12_pct"] > 0).sum())})
    sp_tab = pd.DataFrame(rows).join(n_loc, on="species")
    sp_tab["share_past_heat_limit_today"] = sp_tab["species"].map(
        base.assign(p=base["bio5"] > limit).groupby("species")["p"].mean())
    sp_tab = sp_tab.sort_values(["scenario", "share_past_heat_limit_median", "warming_bio5_C_median"],
                                ascending=[True, False, False])
    RESULTS.mkdir(parents=True, exist_ok=True)
    sp_tab.round(3).to_csv(RESULTS / "species_exposure.csv", index=False)

    # 2. Own envelope for species with enough localities
    env = base.groupby("species")[["bio1", "bio5", "bio12"]].agg(["min", "max"])
    big = n_loc[n_loc >= MIN_ENVELOPE_N].index
    f2 = fut[fut["species"].isin(big)].copy()
    outside = np.zeros(len(f2), dtype=bool)
    for v in ["bio1", "bio5"]:
        lo = f2["species"].map(env[(v, "min")])
        hi = f2["species"].map(env[(v, "max")])
        outside |= ((f2[v] < lo) | (f2[v] > hi)).to_numpy()
    f2["outside"] = outside
    em = f2.groupby(["species", "scenario", "model"])["outside"].mean().reset_index()
    env_tab = summarize(em, "outside", ["species", "scenario"]).reset_index().join(n_loc, on="species")
    env_tab.round(3).to_csv(RESULTS / "envelope_exposure.csv", index=False)

    # Headline numbers
    genus = fut.groupby(["scenario", "model"]).agg(share=("past_limit", "mean"), d5=("d_bio5", "median"),
                                                  d1=("d_bio1", "median")).reset_index()
    head = []
    for ssp, g in genus.groupby("scenario"):
        head.append({"scenario": SCENARIOS[ssp],
                     "localities_past_heat_limit_pct_median": 100 * g["share"].median(),
                     "localities_past_heat_limit_pct_range": f"{100*g['share'].min():.0f}-{100*g['share'].max():.0f}",
                     "warming_warmest_month_C_median": g["d5"].median(),
                     "warming_annual_mean_C_median": g["d1"].median(),
                     "species_majority_past_limit": int((sp_tab[sp_tab.scenario == ssp]
                                                         ["share_past_heat_limit_median"] > 0.5).sum())})
    head = pd.DataFrame(head)
    head.round(2).to_csv(RESULTS / "genus_summary.csv", index=False)
    print(f"Genus heat limit (95th pct of today's bio5 at known sites): {limit:.1f} °C")
    print(f"Species: {len(n_loc)} with >=1 locality; {len(big)} with >={MIN_ENVELOPE_N}")
    print(head.round(2).to_string(index=False))
    print("\nOwn-envelope test (median share of localities outside, model range):")
    piv = env_tab.pivot(index="species", columns="scenario", values=["median", "low", "high"])
    print(piv.round(2).to_string())

    FIGURES.mkdir(parents=True, exist_ok=True)
    plot_map(fut, limit)
    plot_envelope(env_tab)
    plot_data_gap(n_loc)
    return limit


def plot_map(fut, limit):
    grid = xr.open_dataarray(DATA / "grid_bio5.nc")
    now = grid.sel(run="baseline|baseline")
    runs585 = [r for r in grid.run.values if r.endswith("|ssp585")]
    delta = (grid.sel(run=runs585) - now).median("run")
    regions = gpd.read_file(HERE.parent / "data" / "external" / "wgsrpd" / "level3.geojson")
    # CHELSA has values over the ocean too; keep land only (cells inside a TDWG region)
    xx, yy = np.meshgrid(delta.x.values, delta.y.values)
    cells = gpd.GeoDataFrame(geometry=gpd.points_from_xy(xx.ravel(), yy.ravel()), crs="EPSG:4326")
    land = gpd.sjoin(cells, regions[["geometry"]], how="left", predicate="within")
    on_land = ~land.index.duplicated() & land["index_right"].notna()
    land_mask = np.zeros(xx.size, dtype=bool)
    land_mask[land.index[on_land]] = True
    delta = delta.where(land_mask.reshape(xx.shape))
    fig, ax = plt.subplots(figsize=(7.2, 8.0), dpi=200)
    bounds = [0, 1, 1.5, 2, 2.5, 3, 3.5, 6]
    cmap, norm = ListedColormap(WARM_RAMP), BoundaryNorm(bounds, len(WARM_RAMP))
    m = ax.pcolormesh(delta.x, delta.y, delta.values, cmap=cmap, norm=norm, shading="nearest",
                      rasterized=True)
    regions.boundary.plot(ax=ax, color="#ffffff", linewidth=0.5)
    # Localities: whether the median model puts them past the genus heat limit
    med = fut[fut.scenario == "ssp585"].groupby(["key"]).agg(
        bio5=("bio5", "median")).join(pd.read_csv(DATA / "occurrences_clean.csv").set_index("key"))
    hot = med["bio5"] > limit
    ax.scatter(med.loc[~hot, "decimalLongitude"], med.loc[~hot, "decimalLatitude"], s=16, facecolor="#ffffff",
               edgecolor=INK, linewidth=0.8, label="Stays below the heat limit", zorder=3)
    ax.scatter(med.loc[hot, "decimalLongitude"], med.loc[hot, "decimalLatitude"], s=18, marker="^",
               facecolor=INK, edgecolor="#ffffff", linewidth=0.6, label="Passes the heat limit", zorder=4)
    # The grid is wider (for the website globe); the figure stays on the Dracula range
    ax.set_xlim(-96, -68)
    ax.set_ylim(-12, 20)
    ax.set_aspect("equal")
    ax.set_xlabel(""); ax.set_ylabel("")
    ax.set_facecolor("#eef2f6")
    ax.tick_params(length=0)
    ax.set_xticks([-90, -80, -70]); ax.set_xticklabels(["90°W", "80°W", "70°W"])
    ax.set_yticks([-10, 0, 10, 20]); ax.set_yticklabels(["10°S", "0°", "10°N", "20°N"])
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(m, ax=ax, orientation="horizontal", fraction=0.04, pad=0.04, ticks=bounds[:-1])
    cb.set_label("Warming of the warmest month by 2041–2070, SSP5-8.5 (°C, median of 5 models)", color=INK)
    cb.outline.set_visible(False)
    cb.ax.tick_params(length=0, colors=MUTED)
    ax.legend(loc="lower left", frameon=True, facecolor="#ffffff", edgecolor=GRID_INK, fontsize=9, framealpha=1,
              title=f"Dracula localities (n={len(med)})\nheat limit = {limit:.1f} °C", title_fontsize=9)
    ax.set_title("Where Dracula orchids grow, and how much hotter it gets", loc="left", color=INK,
                 fontsize=12, fontweight="bold", pad=10)
    fig.text(0.02, 0.005, "Occurrences: GBIF, cleaned and thinned. Climate: CHELSA v2.1. Regions: TDWG WGSRPD.",
             color=MUTED, fontsize=7.5)
    fig.savefig(FIGURES / "map_warming.png", bbox_inches="tight")
    plt.close(fig)


def plot_envelope(env_tab):
    t = env_tab.pivot(index="species", columns="scenario", values=["median", "low", "high"])
    order = t[("median", "ssp585")].sort_values().index
    n = env_tab.drop_duplicates("species").set_index("species")["localities"]
    fig, ax = plt.subplots(figsize=(7.2, 0.42 * len(order) + 1.6), dpi=200)
    y = np.arange(len(order))
    for off, ssp in [(0.16, "ssp126"), (-0.16, "ssp585")]:
        med = 100 * t.loc[order, ("median", ssp)]
        lo = 100 * t.loc[order, ("low", ssp)]
        hi = 100 * t.loc[order, ("high", ssp)]
        ax.hlines(y + off, lo, hi, color=SCEN_COLOR[ssp], linewidth=2, alpha=0.45)
        ax.scatter(med, y + off, s=42, color=SCEN_COLOR[ssp], edgecolor="#ffffff", linewidth=1.5,
                   zorder=3, label=SCENARIOS[ssp])
    ax.set_yticks(y)
    ax.set_yticklabels([f"D. {s.split()[1]}  (n={n[s]})" for s in order], fontstyle="italic", color=INK)
    ax.set_xlim(-2, 102)
    ax.set_xlabel("Share of known localities outside the species' current temperature range by 2041–2070 (%)")
    ax.xaxis.grid(True, color=GRID_INK, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2, frameon=False, fontsize=9,
              title="Dot = median of 5 models, line = range across models", title_fontsize=8.5,
              alignment="left")
    ax.set_title("Species with at least 5 usable localities", loc="left", color=INK, fontsize=12,
                 fontweight="bold", pad=44)
    fig.savefig(FIGURES / "species_envelope.png", bbox_inches="tight")
    plt.close(fig)


def plot_data_gap(n_loc):
    raw = pd.read_csv(DATA / "occurrences_raw.csv")
    labels = ["0 usable", "1", "2–4", "5–9", "10+"]
    all_sp = pd.Series(0, index=sorted(raw["species"].dropna().unique())).add(n_loc, fill_value=0)
    counts = pd.cut(all_sp, [-1, 0, 1, 4, 9, 1e9], labels=labels).value_counts().reindex(labels)
    fig, ax = plt.subplots(figsize=(6.4, 3.0), dpi=200)
    bars = ax.bar(labels, counts.values, color="#257de0", width=0.6)
    for b, v in zip(bars, counts.values):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.6, str(v), ha="center", color=INK, fontsize=9)
    ax.set_ylim(0, counts.max() * 1.15)
    ax.set_xlabel("Clean wild localities per species")
    ax.set_ylabel("Species")
    ax.yaxis.grid(True, color=GRID_INK, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    ax.set_title(f"Most of the {len(all_sp)} species on GBIF have almost no usable records",
                 loc="left", color=INK, fontsize=11, fontweight="bold")
    fig.savefig(FIGURES / "data_gap.png", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()
