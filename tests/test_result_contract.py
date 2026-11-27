"""Integration contract: solver output and the example file must match RESULT_SCHEMA."""
import json

import jsonschema
import pytest

from mseto import specsheet
from mseto.data_loader import ROOT, list_templates, load_ingredients, load_template
from mseto.schema import RESULT_SCHEMA
from mseto.solver import solve


def test_example_result_matches_schema():
    jsonschema.validate(json.loads((ROOT / "examples/sample_result.json").read_text()), RESULT_SCHEMA)


@pytest.mark.parametrize("tid", list_templates())
def test_solver_output_matches_schema(tid):
    jsonschema.validate(solve(load_ingredients(), load_template(tid)), RESULT_SCHEMA)


def test_infeasible_output_matches_schema():
    r = solve(load_ingredients(), load_template("school_uji"), extra_limits={"protein_g": {"min": 60}})
    jsonschema.validate(r, RESULT_SCHEMA)


def test_specsheet_renders_from_example():
    result = json.loads((ROOT / "examples/sample_result.json").read_text())
    md = specsheet.render_markdown(result, load_template(result["template_id"]))
    assert "Formulation" in md and "KES" in md


@pytest.mark.parametrize("tid", list_templates())
def test_templates_have_required_keys(tid):
    t = load_template(tid)
    for key in ["id", "name", "serving_g", "max_cost_per_serving_kes", "nutrients_per_100g"]:
        assert key in t
    assert t["id"] == tid
