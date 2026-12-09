"""
Where each pipeline step reads and writes.

By default everything lives in the project folder (data/raw, greenhouse.sqlite,
data/review, output). Set GREENHOUSE_DATA to point the pipeline at another folder
with the same layout, e.g. the synthetic sample:

    GREENHOUSE_DATA=sample bash run_all.sh

Public reference data (WCVP, region boundaries, the Red List cache) is shared and
always lives in data/external under the project folder.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = Path(os.environ.get("GREENHOUSE_DATA") or ROOT)
if not WORK.is_absolute():
    WORK = (Path.cwd() / WORK).resolve()

RAW = WORK / "data" / "raw"
INTERIM = WORK / "data" / "interim"
REVIEW = WORK / "data" / "review"
DB = WORK / "greenhouse.sqlite"
OUTPUT = WORK / "output"

EXTERNAL = ROOT / "data" / "external"
SCHEMA = ROOT / "schema.sql"
