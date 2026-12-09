"""Lets the tests import the pipeline scripts, whose file names start with a number."""
import importlib.util
import sys
from pathlib import Path

PIPELINE = Path(__file__).resolve().parent.parent / "pipeline"
sys.path.insert(0, str(PIPELINE))


def load_step(filename):
    spec = importlib.util.spec_from_file_location(filename.replace(".py", ""), PIPELINE / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
