"""Least-cost blend solver. Owner: optimization workstream.

WORKING NOW (walking skeleton):
  - shares sum to 1, ingredient min/max limits
  - nutrient min/max per 100 g from the template
  - max cost per serving
  - Track 3 hard rules: no-soaking and max-prep-time filters
  - optional template key exclude_ingredients (set by a brief, e.g. "no soy")

TODO (see TASKS.md):
  O2  DIAAS as nine linear constraints        (quality.diaas_min)
  O3  phytate:Zn molar ratio as linear constraint (quality.phytate_zn_molar_max)
  O4  max_ingredients via binary variables (MIP)  [stretch]
  O5  Pareto sweep: cost vs DIAAS (epsilon-constraint) -> pareto() below
"""
import pulp

from . import nutrition
from .schema import NUTRIENTS

PLACEHOLDER_NOTICE = ("Using PLACEHOLDER ingredient data. Numbers are illustrative only; "
                      "all quality scores are estimates.")
REAL_NOTICE = "Ingredient data from {path}. Protein-quality scores are estimates."


def _solver():
    available = pulp.listSolvers(onlyAvailable=True)
    if "PULP_CBC_CMD" in available:          # bundled with pulp 2.x on Windows/Mac/Linux
        return pulp.PULP_CBC_CMD(msg=False)
    if "HiGHS" in available:
        return pulp.HiGHS(msg=False)
    raise RuntimeError(f"No LP solver available (found {available}). `pip install highspy`.")


def eligible_ingredients(ing, template, overrides=None):
    """Apply Track 3 hard rules and the optional `exclude_ingredients` list.
    `overrides` lets the UI toggle Track 3 rules on/off."""
    rules = {**template.get("track3", {}), **(overrides or {})}
    mask = ing["price_kes_per_kg"] > 0
    excluded = template.get("exclude_ingredients") or []
    if excluded:
        mask &= ~ing.index.isin(excluded)
    if rules.get("no_soaking"):
        mask &= ~ing["requires_soaking"]
    if rules.get("max_prep_minutes") is not None:
        mask &= ing["prep_minutes"] <= rules["max_prep_minutes"]
    return ing[mask]


def solve(ing, template, track3_overrides=None, price_multipliers=None, extra_limits=None):
    """Return a result dict matching schema.RESULT_SCHEMA.

    price_multipliers: {"beans_dry": 1.3, ...} for the 'price shock' demo.
    extra_limits: {"protein_g": {"min": 16}} to override template nutrient limits (Pareto sweeps).
    """
    ing = ing.copy()
    for i, m in (price_multipliers or {}).items():
        if i in ing.index:
            ing.loc[i, "price_kes_per_kg"] *= m

    limits = {**template.get("nutrients_per_100g", {}), **(extra_limits or {})}
    shares, status = solve_shares(ing, template, track3_overrides, extra_limits)
    if shares is None:
        return _empty_result(template, ing, "infeasible",
                             [f"No blend satisfies all constraints (solver status: {status}). "
                              "Try relaxing a target or adding ingredients."])
    return build_result(shares, ing, template, limits)


def solve_shares(ing, template, track3_overrides=None, extra_limits=None, objective_prices=None):
    """Solve the LP and return (shares dict, status). shares is None when infeasible.

    objective_prices: optional {id: KES/kg} used ONLY in the objective. The cost-per-serving
    constraint always uses the real prices in `ing`, so every solution is genuinely within budget.
    mseto.bo uses this to find many different feasible blends (see bo.feasible_candidates).
    """
    pool = eligible_ingredients(ing, template, track3_overrides)
    ids = list(pool.index)
    limits = {**template.get("nutrients_per_100g", {}), **(extra_limits or {})}
    serving_kg = template["serving_g"] / 1000

    prob = pulp.LpProblem(template["id"], pulp.LpMinimize)
    x = {i: pulp.LpVariable(f"x_{i}", lowBound=0, upBound=1) for i in ids}

    cost_per_kg = pulp.lpSum(x[i] * float(pool.loc[i, "price_kes_per_kg"]) for i in ids)
    if objective_prices is None:
        prob += cost_per_kg
    else:
        prob += pulp.lpSum(x[i] * float(objective_prices.get(i, pool.loc[i, "price_kes_per_kg"]))
                           for i in ids)
    prob += pulp.lpSum(x.values()) == 1, "shares_sum_to_1"

    for i, lim in template.get("ingredient_limits", {}).items():
        if i in x:
            if "max" in lim:
                prob += x[i] <= lim["max"], f"max_share_{i}"
            if "min" in lim:
                prob += x[i] >= lim["min"], f"min_share_{i}"

    for nut, lim in limits.items():
        expr = pulp.lpSum(x[i] * float(pool.loc[i, nut]) for i in ids)
        if "min" in lim:
            prob += expr >= lim["min"], f"min_{nut}"
        if "max" in lim:
            prob += expr <= lim["max"], f"max_{nut}"

    if template.get("max_cost_per_serving_kes") is not None:
        prob += cost_per_kg * serving_kg <= template["max_cost_per_serving_kes"], "max_cost"

    # TODO(O2): DIAAS constraints. For each amino acid a, with T = quality.diaas_min, R = pattern:
    #   sum_i x_i*protein_i*aa_i[a]*dig_i  >=  T * R[a] * sum_i x_i*protein_i
    # TODO(O3): phytate:Zn.  sum_i x_i*phytate_i/660  <=  15 * sum_i x_i*zinc_i/65.4
    # TODO(O4, stretch): binary y_i, x_i <= y_i, sum y_i <= max_ingredients

    prob.solve(_solver())
    status = pulp.LpStatus[prob.status]
    if status != "Optimal":
        return None, status
    return {i: x[i].value() for i in ids if x[i].value() and x[i].value() > 1e-6}, status


def build_result(shares, ing, template, limits=None):
    limits = limits or template.get("nutrients_per_100g", {})
    per_100g = {n: round(nutrition.blend_per_100g(shares, ing, n), 3) for n in NUTRIENTS}
    per_kg = sum(s * float(ing.loc[i, "price_kes_per_kg"]) for i, s in shares.items())
    protein = per_100g["protein_g"]
    q = template.get("quality", {})
    diaas, limiting = nutrition.estimate_diaas(shares, ing, q.get("reference_pattern", "older_child"))
    pdcaas = nutrition.estimate_pdcaas(shares, ing, q.get("reference_pattern", "older_child"))
    phy_zn = nutrition.phytate_zn_molar(shares, ing)

    checks = []
    for nut, lim in limits.items():
        for kind in ("min", "max"):
            if kind in lim:
                v = per_100g.get(nut)
                ok = v >= lim[kind] - 1e-6 if kind == "min" else v <= lim[kind] + 1e-6
                checks.append({"name": nut, "value": v, "limit": lim[kind], "kind": kind, "ok": ok})
    cost_serving = per_kg * template["serving_g"] / 1000
    if template.get("max_cost_per_serving_kes") is not None:
        lim = template["max_cost_per_serving_kes"]
        checks.append({"name": "cost_per_serving_kes", "value": round(cost_serving, 2),
                       "limit": lim, "kind": "max", "ok": cost_serving <= lim + 1e-6})
    warnings = []
    if "diaas_min" in q:
        checks.append({"name": "diaas_est", "value": diaas, "limit": q["diaas_min"], "kind": "min",
                       "ok": diaas is not None and diaas >= q["diaas_min"] - 1e-6})
        if diaas is None:
            warnings.append("DIAAS not yet implemented (task O2).")
    if "phytate_zn_molar_max" in q:
        lim = q["phytate_zn_molar_max"]
        checks.append({"name": "phytate_zn_molar", "value": phy_zn, "limit": lim, "kind": "max",
                       "ok": phy_zn is not None and phy_zn <= lim})

    return {
        "template_id": template["id"],
        "status": "optimal",
        "blend": [{"id": i, "name": str(ing.loc[i, "name"]), "share": round(s, 4)}
                  for i, s in sorted(shares.items(), key=lambda kv: -kv[1])],
        "per_100g": per_100g,
        "cost": {
            "per_kg_kes": round(per_kg, 2),
            "per_serving_kes": round(cost_serving, 2),
            "per_100g_protein_kes": round(per_kg / 10 / protein * 100, 2) if protein else None,
        },
        "quality": {"diaas_est": diaas, "pdcaas_est": pdcaas, "limiting_amino_acid": limiting,
                    "phytate_zn_molar": round(phy_zn, 2) if phy_zn is not None else None},
        "constraints": checks,
        "warnings": warnings,
        "data_notice": _notice(ing),
    }


def _notice(ing):
    if ing.attrs.get("is_placeholder"):
        return PLACEHOLDER_NOTICE
    return REAL_NOTICE.format(path=ing.attrs.get("path", "?"))


def _empty_result(template, ing, status, warnings):
    return {"template_id": template["id"], "status": status, "blend": [], "per_100g": {},
            "cost": {"per_kg_kes": None, "per_serving_kes": None, "per_100g_protein_kes": None},
            "quality": {"diaas_est": None, "pdcaas_est": None, "limiting_amino_acid": None,
                        "phytate_zn_molar": None},
            "constraints": [], "warnings": warnings, "data_notice": _notice(ing)}


def pareto(ing, template, protein_steps=None):
    """TODO(O5): epsilon-constraint sweep. Starter version sweeps the protein minimum;
    switch to a DIAAS sweep once O2 lands. Returns a list of result dicts."""
    steps = protein_steps or [10, 12, 14, 16, 18, 20]
    return [solve(ing, template, extra_limits={"protein_g": {"min": p}}) for p in steps]
