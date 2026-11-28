"""Brief -> template tests (task A4). The LLM is always mocked: no network in tests."""
import json

import pytest

from mseto import brief
from mseto.data_loader import load_ingredients
from mseto.solver import solve

DEMO_BRIEF = "cheap uji for nursery kids, under 10 bob a cup, no soy"


@pytest.fixture(scope="module")
def ing():
    return load_ingredients()


def test_demo_brief_becomes_a_template_and_solves_without_soy(ing, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    t = brief.brief_to_template(DEMO_BRIEF, ing)
    assert t["id"] == "complementary_6_23m"
    assert t["max_cost_per_serving_kes"] == 10
    assert "soy_flour_toasted" in t["exclude_ingredients"]
    r = solve(ing, t)
    assert r["status"] == "optimal"
    assert "soy_flour_toasted" not in [b["id"] for b in r["blend"]]


@pytest.mark.parametrize("text, base, cost", [
    ("school porridge below KES 9 per serving", "school_uji", 9),
    ("weaning flour for babies, less than 12 shillings", "complementary_6_23m", 12),
    ("uji for 6-23 months", "complementary_6_23m", None),
    ("protein uji for class 3 pupils", "school_uji", None),
])
def test_rules_parser_base_and_cost(ing, text, base, cost):
    got_base, patch = brief.parse_brief_rules(text, ing)
    assert got_base == base
    assert patch.get("max_cost_per_serving_kes") == cost


def test_rules_parser_exclusions_and_soaking(ing):
    _, patch = brief.parse_brief_rules("no beans, without groundnuts, no added sugar, no soaking", ing)
    assert {"bean_flour_precooked", "beans_dry", "groundnut_flour_roasted", "sugar"} <= \
        set(patch["exclude_ingredients"])
    assert "soy_flour_toasted" not in patch["exclude_ingredients"]
    assert patch["track3"] == {"no_soaking": True}


def test_validator_rejects_unknown_key():
    with pytest.raises(brief.BriefError, match="unknown key"):
        brief.validate_patch({"protein_target": 20})


def test_validator_rejects_negative_cost():
    with pytest.raises(brief.BriefError, match="max_cost_per_serving_kes"):
        brief.validate_patch({"max_cost_per_serving_kes": -5})


def test_validator_rejects_bad_nested_values(ing):
    bad = [{"nutrients_per_100g": {"protein_g": {"min": 500}}},
           {"nutrients_per_100g": {"vitamin_x": {"min": 1}}},
           {"ingredient_limits": {"sugar": {"max": 1.5}}},
           {"exclude_ingredients": ["unobtainium"]},
           {"track3": {"no_soaking": "yes"}}]
    for patch in bad:
        with pytest.raises(brief.BriefError):
            brief.validate_patch(patch, ing.index)
    assert brief.validate_patch({"track3": {"max_prep_minutes": 15}}, ing.index)


class FakeLLM:
    def __init__(self, reply):
        self.reply = reply

    def complete(self, system, user):
        assert "JSON" in system
        return self.reply


def test_bad_llm_output_falls_back_to_rules(ing):
    t = brief.brief_to_template(DEMO_BRIEF, ing, client=FakeLLM('{"patch": {"evil": 1}}'))
    assert t["brief"]["source"] == "rules" and t["max_cost_per_serving_kes"] == 10


def test_llm_path_with_mocked_client(ing):
    reply = json.dumps({"base_template_id": "school_uji",
                        "patch": {"max_cost_per_serving_kes": 9,
                                  "exclude_ingredients": ["sugar"]}})
    t = brief.brief_to_template("a school uji under nine shillings, no sugar", ing,
                                client=FakeLLM(reply))
    assert t["brief"]["source"] == "llm"
    assert t["id"] == "school_uji" and t["max_cost_per_serving_kes"] == 9
    assert t["exclude_ingredients"] == ["sugar"]


def test_llm_reply_in_code_fences_and_invented_ingredient_falls_back(ing):
    fenced = "```json\n" + json.dumps({"base_template_id": "school_uji",
                                         "patch": {"max_cost_per_serving_kes": 9}}) + "\n```"
    assert brief.brief_to_template("x", ing, client=FakeLLM(fenced))["max_cost_per_serving_kes"] == 9
    bad = json.dumps({"base_template_id": "school_uji",
                      "patch": {"exclude_ingredients": ["unicorn_flour"]}})
    assert brief.brief_to_template("x", ing, client=FakeLLM(bad))["brief"]["source"] == "rules"


def test_explanation_uses_client_and_falls_back(ing):
    from mseto import specsheet
    t = brief.brief_to_template(DEMO_BRIEF, ing)
    r = solve(ing, t)
    assert specsheet.explain_with_llm(r, client=FakeLLM("Because maize and milk are cheap.")) \
        == "Because maize and milk are cheap."

    class Broken:
        def complete(self, system, user):
            raise RuntimeError("network down")
    assert specsheet.explain_with_llm(r, client=Broken()) is None
