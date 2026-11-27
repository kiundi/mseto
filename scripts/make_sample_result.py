"""Regenerate examples/sample_result.json from the current solver.
Run after any change to the result format:  python scripts/make_sample_result.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mseto.data_loader import ROOT, load_ingredients, load_template  # noqa: E402
from mseto.solver import solve  # noqa: E402

result = solve(load_ingredients(), load_template("school_uji"))
out = ROOT / "examples" / "sample_result.json"
out.write_text(json.dumps(result, indent=2))
print(f"wrote {out}")
