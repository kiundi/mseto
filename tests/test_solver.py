"""Optimization workstream tests."""
import pytest

from mseto import nutrition
from mseto.data_loader import list_templates, load_ingredients, load_template
from mseto.solver import pareto, solve


@pytest.fixture(scope="module")
def ing():
    return load_ingredients()


@pytest.mark.parametrize("tid", list_templates())
def test_every_template_is_feasible(ing, tid):
    assert solve(ing, load_template(tid))["status"] == "optimal"


def test_shares_sum_to_one(ing):
    r = solve(ing, load_template("school_uji"))
    assert abs(sum(b["share"] for b in r["blend"]) - 1) < 1e-4


@pytest.mark.parametrize("tid", list_templates())
def test_all_constraints_hold(ing, tid):
    r = solve(ing, load_template(tid))
    for c in r["constraints"]:
        assert c["ok"], c


def test_no_soaking_rule_excludes_dry_beans(ing):
    t = load_template("school_uji")
    r = solve(ing, t, {"no_soaking": True}, price_multipliers={"beans_dry": 0.01})
    assert "beans_dry" not in [b["id"] for b in r["blend"]]


def test_impossible_target_reports_infeasible(ing):
    r = solve(ing, load_template("school_uji"), extra_limits={"protein_g": {"min": 60}})
    assert r["status"] == "infeasible" and r["warnings"]


def test_pareto_cost_is_non_decreasing_as_diaas_rises(ing):
    front = [r for r in pareto(ing, load_template("school_uji")) if r["status"] == "optimal"]
    assert len(front) >= 3
    costs = [r["cost"]["per_serving_kes"] for r in front]
    assert all(b >= a - 1e-6 for a, b in zip(costs, costs[1:])), costs
    for r in front:
        assert r["quality"]["diaas_est"] >= r["diaas_target"] - 1e-3


def test_bean_only_is_limited_by_sulphur_amino_acids(ing):
    _, limiting = nutrition.estimate_diaas({"bean_flour_precooked": 1.0}, ing)
    assert limiting == "saa"


def test_maize_only_is_limited_by_lysine(ing):
    diaas, limiting = nutrition.estimate_diaas({"maize_flour": 1.0}, ing)
    assert limiting == "lys" and diaas < 0.75


def test_pdcaas_is_truncated_at_one(ing):
    assert nutrition.estimate_pdcaas({"soy_flour_toasted": 1.0}, ing) <= 1.0


def test_diaas_constraint_is_met(ing):
    r = solve(ing, load_template("school_uji"))
    assert next(c for c in r["constraints"] if c["name"] == "diaas_est")["ok"]


def test_phytate_constraint_is_met(ing):
    r = solve(ing, load_template("school_uji"))
    assert next(c for c in r["constraints"] if c["name"] == "phytate_zn_molar")["ok"]


def test_max_ingredients_respected(ing):
    t = load_template("school_uji")
    t["max_ingredients"] = 1
    t["nutrients_per_100g"] = {"protein_g": {"min": 12}}
    t["max_cost_per_serving_kes"] = None
    t["quality"] = {}      # isolate the ingredient-count rule
    r = solve(ing, t)      # without binaries the LP mixes maize + soy (2 items)
    assert r["status"] == "optimal" and len(r["blend"]) <= 1


def test_max_ingredients_holds_for_templates(ing):
    for tid in list_templates():
        t = load_template(tid)
        r = solve(ing, t)
        assert len(r["blend"]) <= t["max_ingredients"]


def test_adoption_weight_lowers_raw_legume_share():
    """O6: raising the adoption-penalty weight lowers the raw-legume share."""
    from mseto.data_loader import DATA_DIR
    sample = load_ingredients(DATA_DIR / "ingredients_sample.csv")
    t = load_template("school_uji")
    t["quality"] = {}
    t["max_cost_per_serving_kes"] = None
    off = {"no_soaking": False, "max_prep_minutes": 500}
    cheap_beans = {"beans_dry": 0.3}

    def raw_share(weight):
        t["adoption_weight"] = weight
        r = solve(sample, t, off, price_multipliers=cheap_beans)
        return sum(b["share"] for b in r["blend"] if b["id"] == "beans_dry")

    assert raw_share(0) > 0.05
    assert raw_share(300) < raw_share(0)


def test_adoption_weight_does_not_change_reported_cost_definition(ing):
    t = load_template("school_uji")
    t["adoption_weight"] = 50
    r = solve(ing, t)
    per_kg = sum(b["share"] * ing.loc[b["id"], "price_kes_per_kg"] for b in r["blend"])
    assert abs(per_kg - r["cost"]["per_kg_kes"]) < 0.5
