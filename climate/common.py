"""Shared settings for the Dracula climate-exposure analysis."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"          # downloaded / intermediate files (not in git)
RESULTS = HERE / "results"    # tables (in git)
FIGURES = HERE / "figures"    # charts and maps (in git)

GENUS = "Dracula"
FAMILY = "Orchidaceae"

# CHELSA v2.1 climatologies (Karger et al. 2017, 2021), 30 arc-second (~1 km) grid
CHELSA = "https://os.zhdk.cloud.switch.ch/chelsav2/GLOBAL/climatologies"
BASELINE = "1981-2010"
FUTURE = "2041-2070"
# All five CHELSA CMIP6 models, so the spread between them shows model uncertainty
MODELS = ["GFDL-ESM4", "IPSL-CM6A-LR", "MPI-ESM1-2-HR", "MRI-ESM2-0", "UKESM1-0-LL"]
SCENARIOS = {"ssp126": "SSP1-2.6 (low emissions)", "ssp585": "SSP5-8.5 (very high emissions)"}
# bio1: annual mean temperature, bio5: max temperature of the warmest month,
# bio12: annual precipitation. Dracula grow in cool, wet cloud forest, so heat
# extremes (bio5) matter as much as the annual mean.
VARIABLES = {"bio1": "Annual mean temperature (°C)",
             "bio5": "Max temperature of warmest month (°C)",
             "bio12": "Annual precipitation (mm)"}


def chelsa_url(var, model=None, ssp=None):
    if model is None:
        return f"{CHELSA}/{BASELINE}/bio/CHELSA_{var}_{BASELINE}_V.2.1.tif"
    return (f"{CHELSA}/{FUTURE}/{model}/{ssp}/bio/"
            f"CHELSA_{var}_{FUTURE}_{model.lower()}_{ssp}_V.2.1.tif")
