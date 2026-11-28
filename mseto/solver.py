"""Least-cost blend solver. Owner: optimization workstream.

Constraints:
  - shares sum to 1, ingredient min/max limits
  - nutrient min/max per 100 g from the template (as-is, or per 100 g dry matter for
    nutrients listed in the optional template key dry_matter_basis; needs a water_g column)
  - max cost per serving
  - Track 3 hard rules: no-soaking and max-prep-time filters
  - optional template key exclude_ingredients (set by a brief, e.g. "no soy")

  - DIAAS as nine linear constraints           (quality.diaas_min)
  - phytate:Zn molar ratio as a linear constraint (quality.phytate_zn_molar_max)
  - max_ingredients via binary variables (MIP)
  - Pareto sweep: cost vs DIAAS (epsilon-constraint) -> pareto()
"""
import copy

import pandas as pd
import pulp

from . import nutrition
from .schema import AMINO_ACIDS, NUTRIENTS, PHYTATE_MW, REFERENCE_PATTERNS, ZINC_MW

# Adoption risk heuristic (task O6; spec in docs/adoption_penalties.md). Per unit share of the
# blend, for legumes by process: (beany-flavour risk, flatulence risk). A HEURISTIC, not data.
ADOPTION_RISK = {
    "raw": (1.0, 1.0),
    "precooked": (0.5, 0.6),
    "roasted": (0.3, 0.7),
    "toasted": (0.4, 0.6),
}


def adoption_risk(row):
    """Flavour + flatulence risk per unit share for one ingredient (0 for non-legumes)."""
    if row.get("group") != "legume":
        return 0.0
    flavour, flatulence = ADOPTION_RISK.get(row.get("process_variant"), (1.0, 1.0))
    return flavour + flatulence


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

    Optional template key adoption_weight (KES/kg per unit of adoption risk, default 0) adds a
    soft penalty for beany flavour and flatulence to the objective (task O6). Costs reported in
    the result are always real costs, never the penalised objective.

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
    num = [c for c in pool.columns if pd.api.types.is_numeric_dtype(pool[c])]
    v = pool[num].astype(float).to_dict("index")     # plain floats: ~10x faster than .loc
    limits = {**template.get("nutrients_per_100g", {}), **(extra_limits or {})}
    serving_kg = template["serving_g"] / 1000

    prob = pulp.LpProblem(template["id"], pulp.LpMinimize)
    x = {i: pulp.LpVariable(f"x_{i}", lowBound=0, upBound=1) for i in ids}

    cost_per_kg = pulp.lpSum(x[i] * v[i]["price_kes_per_kg"] for i in ids)
    weight = float(template.get("adoption_weight") or 0.0)
    penalty = pulp.lpSum(x[i] * weight * adoption_risk(pool.loc[i]) for i in ids) if weight else 0
    if objective_prices is None:
        prob += cost_per_kg + penalty
    else:
        prob += pulp.lpSum(x[i] * float(objective_prices.get(i, v[i]["price_kes_per_kg"]))
                           for i in ids) + penalty
    prob += pulp.lpSum(x.values()) == 1, "shares_sum_to_1"

    for i, lim in template.get("ingredient_limits", {}).items():
        if i in x:
            if "max" in lim:
                prob += x[i] <= lim["max"], f"max_share_{i}"
            if "min" in lim:
                prob += x[i] >= lim["min"], f"min_share_{i}"

    dm = set(template.get("dry_matter_basis") or [])
    for nut, lim in limits.items():
        for kind in ("min", "max"):
            if kind not in lim:
                continue
            if nut in dm:
                # per 100 g dry matter: sum x*n / sum x*(100-w)/100 vs L, which is linear as
                # sum x*(n - L*(100-w)/100) vs 0
                expr = pulp.lpSum(x[i] * (v[i][nut] - lim[kind] * dry_fraction(v[i])) for i in ids)
                bound = 0
            else:
                expr, bound = pulp.lpSum(x[i] * v[i][nut] for i in ids), lim[kind]
            if kind == "min":
                prob += expr >= bound, f"min_{nut}"
            else:
                prob += expr <= bound, f"max_{nut}"

    if template.get("max_cost_per_serving_kes") is not None:
        prob += cost_per_kg * serving_kg <= template["max_cost_per_serving_kes"], "max_cost"

    q = template.get("quality", {})
    if q.get("diaas_min") is not None:
        # DIAAS >= T  <=>  for every amino acid a:
        #   sum_i x_i*protein_i*aa_i[a]*dig_i  >=  T * R[a] * sum_i x_i*protein_i
        ref = REFERENCE_PATTERNS[q.get("reference_pattern", "older_child")]
        for a in AMINO_ACIDS:
            prob += pulp.lpSum(
                x[i] * v[i]["protein_g"]
                * (v[i][a] * v[i]["ileal_digestibility"]
                   - q["diaas_min"] * ref[a])
                for i in ids) >= 0, f"diaas_{a}"
    if q.get("phytate_zn_molar_max") is not None:
        # phytate/660 <= limit * zinc/65.4   (both per 100 g blend; molar ratio is linear this way)
        prob += pulp.lpSum(
            x[i] * (v[i]["phytate_mg"] / PHYTATE_MW
                    - q["phytate_zn_molar_max"] * v[i]["zinc_mg"] / ZINC_MW)
            for i in ids) <= 0, "phytate_zn"
    max_items = template.get("max_ingredients")
    if max_items:
        # MIP: y_i = 1 if ingredient i is used at all.
        y = {i: pulp.LpVariable(f"y_{i}", cat="Binary") for i in ids}
        for i in ids:
            prob += x[i] <= y[i], f"use_{i}"
        prob += pulp.lpSum(y.values()) <= max_items, "max_ingredients"

    prob.solve(_solver())
    status = pulp.LpStatus[prob.status]
    if status != "Optimal":
        return None, status
    return {i: x[i].value() for i in ids if x[i].value() and x[i].value() > 1e-6}, status


def dry_fraction(row):
    """Dry-matter fraction of an ingredient (row is a dict or Series). Missing water -> 0."""
    w = row.get("water_g", 0.0)
    return (100.0 - (0.0 if w is None or w != w else float(w))) / 100.0


def blend_dry_fraction(shares, ing):
    return sum(s * dry_fraction(ing.loc[i]) for i, s in shares.items())


def build_result(shares, ing, template, limits=None):
    limits = limits or template.get("nutrients_per_100g", {})
    per_100g = {n: round(nutrition.blend_per_100g(shares, ing, n), 3) for n in NUTRIENTS}
    dm = set(template.get("dry_matter_basis") or [])
    dmf = blend_dry_fraction(shares, ing) if dm else 1.0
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
                v = nutrition.blend_per_100g(shares, ing, nut)
                name = nut
                if nut in dm and dmf > 0:
                    v, name = v / dmf, f"{nut}_dm"     # per 100 g dry matter
                tol = 1e-6 * max(1.0, abs(lim[kind]))
                ok = v >= lim[kind] - tol if kind == "min" else v <= lim[kind] + tol
                v = round(v, 3)
                checks.append({"name": name, "value": v, "limit": lim[kind], "kind": kind, "ok": ok})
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
                       "ok": phy_zn is not None and phy_zn <= lim + 1e-6})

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


DIAAS_STEPS = [0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95, 1.00]


def pareto(ing, template, diaas_steps=None, **solve_kwargs):
    """Cost vs protein quality (epsilon-constraint): re-solve with quality.diaas_min set to each
    step. Returns one result dict per step (infeasible steps keep status "infeasible").
    Each result also carries "diaas_target" so the UI can label the points."""
    out = []
    for target in diaas_steps or DIAAS_STEPS:
        t = copy.deepcopy(template)
        t.setdefault("quality", {})["diaas_min"] = target
        r = solve(ing, t, **solve_kwargs)
        r["diaas_target"] = target
        out.append(r)
    return out
