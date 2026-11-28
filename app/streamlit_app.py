"""Mseto demo UI. Owner: app workstream.  Run:  streamlit run app/streamlit_app.py"""
import json
import sys
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mseto import bo, brief, specsheet  # noqa: E402
from mseto.data_loader import (list_counties, list_templates, load_ingredients,  # noqa: E402
                               load_template)
from mseto.solver import pareto, solve  # noqa: E402

st.set_page_config(page_title="Mseto", page_icon="🌾", layout="wide")
st.title("Mseto: design an affordable protein blend")

CHECK_LABELS = {
    "energy_kcal": "Energy (kcal/100 g)", "energy_kcal_dm": "Energy (kcal/100 g dry matter)",
    "protein_g": "Protein (g/100 g)", "protein_g_dm": "Protein (g/100 g dry matter)",
    "fat_g": "Fat (g/100 g)", "fat_g_dm": "Fat (g/100 g dry matter)",
    "fibre_g": "Dietary fibre (g/100 g)", "fibre_g_dm": "Dietary fibre (g/100 g dry matter)",
    "tannin_pct": "Tannin (%)", "cost_per_serving_kes": "Cost per serving (KES)",
    "diaas_est": "Protein quality, DIAAS (est.)", "phytate_zn_molar": "Phytate:zinc molar ratio",
}

# --- Sidebar ----------------------------------------------------------------------------------
counties = list_counties()
county = (st.sidebar.selectbox("Prices from county", counties,
                               index=counties.index("Nairobi") if "Nairobi" in counties else 0)
          if counties else None)
ing = load_ingredients(county=county)

st.sidebar.subheader("Describe your product")
brief_text = st.sidebar.text_area(
    "Describe your product", key="brief_text", label_visibility="collapsed",
    placeholder="e.g. cheap uji for nursery kids, under 10 bob a cup, no soy")
if brief_text.strip():
    template = brief.brief_to_template(brief_text, ing)
    b = template["brief"]
    st.sidebar.info(f"**Template:** {template['name']}  \n"
                    f"**Read from brief ({b['source']}):** `{json.dumps(b['patch'])}`")
    if b["note"]:
        st.sidebar.caption(b["note"])
    st.sidebar.caption("Clear the box to pick a template by hand.")
else:
    template = load_template(st.sidebar.selectbox("Product template", list_templates()))

st.sidebar.subheader("Track 3 adoption rules")
t3 = template.get("track3", {})
no_soak = st.sidebar.toggle("No soaking", value=t3.get("no_soaking", False))
max_prep = st.sidebar.slider("Max prep minutes", 5, 180, t3.get("max_prep_minutes", 20))
template["track3"] = {**t3, "no_soaking": no_soak, "max_prep_minutes": max_prep}
lo, hi = brief.ALLOWED_KEYS["max_cost_per_serving_kes"]
template["max_cost_per_serving_kes"] = st.sidebar.number_input(
    "Max cost per serving (KES)", float(lo), float(hi), float(template["max_cost_per_serving_kes"]))
template["adoption_weight"] = st.sidebar.slider(
    "Avoid beany / gassy legumes (adoption weight)", 0, 100, 0,
    help="Heuristic penalty on raw and lightly processed legumes (docs/adoption_penalties.md). "
         "0 = pure least cost.")

st.sidebar.subheader("Price shock")
shock_item = st.sidebar.selectbox("Ingredient", ["(none)"] + list(ing.index))
shock = st.sidebar.slider("Price change %", -50, 100, 0)
multipliers = {shock_item: 1 + shock / 100} if shock_item != "(none)" else None

overrides = {"no_soaking": no_soak, "max_prep_minutes": max_prep}
result = solve(ing, template, overrides, multipliers)

if ing.attrs.get("is_placeholder"):
    st.warning("Placeholder ingredient data: numbers are illustrative only.")
st.caption(result["data_notice"] + (f" Prices: {county}." if county else "")
           + " A real product needs lab testing.")

designer_tab, taste_tab = st.tabs(["Blend designer", "Taste-test loop"])


def blend_label(shares, top=4):
    items = sorted(((s, i) for i, s in shares.items() if s > 0.005), reverse=True)[:top]
    return ", ".join(f"{ing.loc[i, 'name']} {s * 100:.0f}%" for s, i in items if i in ing.index)


def blend_table(r):
    return pd.DataFrame([{"Ingredient": b["name"], "% of blend": round(b["share"] * 100, 1)}
                         for b in r["blend"]])


def template_key(t):
    return json.dumps({k: v for k, v in t.items() if k != "brief"}, sort_keys=True, default=str)


@st.cache_data(show_spinner="Sweeping protein quality targets...")
def cached_pareto(ing_df, tkey, ov):
    return pareto(ing_df, json.loads(tkey), track3_overrides=ov)


# --- Tab 1: optimizer ------------------------------------------------------------------------
with designer_tab:
    if result["status"] != "optimal":
        st.error(" ".join(result["warnings"]))
        uncapped = solve(ing, {**template, "max_cost_per_serving_kes": None}, overrides, multipliers)
        if uncapped["status"] == "optimal":
            st.info(f"The nutrition targets can be met, but the cheapest such blend costs "
                    f"**KES {uncapped['cost']['per_serving_kes']}** per serving. Raise the cost cap "
                    f"to at least that, or allow more ingredients.")
        else:
            st.info("Even without a cost cap no blend meets every nutrition target with these "
                    "ingredients. Try relaxing a target, the Track 3 rules, or an exclusion.")
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Cost / serving", f"KES {result['cost']['per_serving_kes']}",
                  help=f"{template['serving_g']} g dry flour")
        c2.metric("Protein / 100 g", f"{result['per_100g']['protein_g']:.1f} g")
        c3.metric("Est. DIAAS", result["quality"]["diaas_est"] or "n/a",
                  help=f"Limiting amino acid: {result['quality']['limiting_amino_acid']}")
        c4.metric("Phytate:Zn", result["quality"]["phytate_zn_molar"], help="Below 15 is acceptable")

        left, right = st.columns(2)
        with left:
            st.subheader("Blend")
            st.bar_chart(pd.DataFrame(result["blend"]).set_index("name")["share"], horizontal=True)
        with right:
            st.subheader("Constraint check")
            checks = pd.DataFrame([{
                "": "✅" if c["ok"] else "❌",
                "Check": CHECK_LABELS.get(c["name"], c["name"]),
                "Value": c["value"] if not isinstance(c["value"], float) else round(c["value"], 2),
                "Limit": f"{'≥' if c['kind'] == 'min' else '≤'} {c['limit']}",
            } for c in result["constraints"]])
            st.dataframe(checks, hide_index=True, width="stretch")

        # A3: one-click price shock, before vs after
        st.subheader("Price shock")
        main = [b["id"] for b in result["blend"] if ing.loc[b["id"], "group"] != "cereal"] \
            or [b["id"] for b in result["blend"]]
        s1, s2 = st.columns([2, 1])
        shocked_id = s1.selectbox("What if this ingredient's price rises 30%?", main,
                                  format_func=lambda i: ing.loc[i, "name"], key="shock_pick")
        if s2.button("Apply +30%", key="shock_button") or st.session_state.get("shock_on"):
            st.session_state["shock_on"] = True
            after = solve(ing, template, overrides,
                          {**(multipliers or {}), shocked_id: (multipliers or {}).get(shocked_id, 1) * 1.3})
            b1, b2 = st.columns(2)
            with b1:
                st.markdown(f"**Before** · KES {result['cost']['per_serving_kes']} / serving")
                st.dataframe(blend_table(result), hide_index=True, width="stretch")
            with b2:
                if after["status"] == "optimal":
                    delta = after["cost"]["per_serving_kes"] - result["cost"]["per_serving_kes"]
                    st.markdown(f"**After {ing.loc[shocked_id, 'name']} +30%** · "
                                f"KES {after['cost']['per_serving_kes']} / serving ({delta:+.2f})")
                    st.dataframe(blend_table(after), hide_index=True, width="stretch")
                else:
                    st.error("No blend meets every target after this shock.")

        # A2: cost vs protein quality (DIAAS sweep, epsilon-constraint)
        st.subheader("Cost vs protein quality")
        front = [r for r in cached_pareto(ing, template_key(template), overrides)
                 if r["status"] == "optimal"]
        if front:
            pts = pd.DataFrame([{"Target DIAAS": r["diaas_target"],
                                 "Estimated DIAAS": r["quality"]["diaas_est"],
                                 "Cost per serving (KES)": r["cost"]["per_serving_kes"],
                                 "Blend": blend_label({b["id"]: b["share"] for b in r["blend"]})}
                                for r in front])
            line = alt.Chart(pts).mark_line(point=True).encode(
                x=alt.X("Estimated DIAAS:Q", scale=alt.Scale(zero=False)),
                y=alt.Y("Cost per serving (KES):Q", scale=alt.Scale(zero=False)),
                tooltip=list(pts.columns))
            here = alt.Chart(pd.DataFrame([{
                "Estimated DIAAS": result["quality"]["diaas_est"],
                "Cost per serving (KES)": result["cost"]["per_serving_kes"]}])).mark_point(
                size=220, filled=True, color="#d62728").encode(
                x="Estimated DIAAS:Q", y="Cost per serving (KES):Q")
            st.altair_chart(line + here, width="stretch")
            st.caption("Each point re-solves with a higher DIAAS floor; the red dot is the current blend. "
                       "Missing points are infeasible.")

        st.subheader("Spec sheet")
        st.markdown(specsheet.explain_with_llm(result) or specsheet.render_markdown(result, template))
        for w in result["warnings"]:
            st.warning(w)


# --- Tab 2: taste-test loop (Bayesian optimization) -------------------------------------------
@st.cache_data(show_spinner="Finding optimizer-approved blends...")
def cached_candidates(ing_df, tkey):
    return bo.feasible_candidates(ing_df, json.loads(tkey))


with taste_tab:
    st.info("Scores come from a **synthetic** taste panel (`mseto.bo.simulate_panel`) unless you "
            "upload real panel scores below. Every proposed blend already passes the optimizer's "
            "nutrition and price checks.")
    tkey = template_key(template)
    ss = st.session_state
    if ss.get("taste_key") != tkey:          # new product -> start a fresh loop
        ss.taste_key = tkey
        ss.taste_history = pd.DataFrame()
        ss.taste_random = []
        ss.taste_proposals = []
        ss.taste_round = 0

    candidates = cached_candidates(ing, tkey)
    if not candidates:
        st.error("No feasible blends for this product, so there is nothing to taste. "
                 "Relax a target in the sidebar.")
    else:
        st.caption(f"{len(candidates)} optimizer-approved candidate blends "
                   "(base prices; the price shock is ignored here).")

        def propose():
            ss.taste_proposals = bo.propose_next(ss.taste_history, ing, template, n=3,
                                                 seed=ss.taste_round, candidates=candidates)

        b1, b2 = st.columns(2)
        if b1.button("Propose next 3", key="propose_next"):
            propose()
        if b2.button("Simulate a panel round", key="simulate_round", type="primary"):
            if not ss.taste_proposals:
                propose()
            rnd = ss.taste_round
            rows = []
            for j, p in enumerate(ss.taste_proposals):
                shares = bo.result_shares(p)
                score = bo.simulate_panel(shares, ing, np.random.default_rng([rnd, j]))
                rows.append(bo.shares_to_row(shares, rnd, score))
            ss.taste_history = pd.concat([ss.taste_history, pd.DataFrame(rows)], ignore_index=True)
            # Baseline for comparison: 3 random optimizer-approved blends per round.
            rng = np.random.default_rng(10_000 + rnd)
            for j, k in enumerate(rng.choice(len(candidates), 3, replace=False)):
                ss.taste_random.append({"round": rnd, "score": bo.simulate_panel(
                    candidates[k], ing, np.random.default_rng([rnd, j, 1]))})
            ss.taste_round += 1
            propose()

        with st.expander("Use real panel scores instead"):
            st.caption("CSV with one column per ingredient id (shares 0-1), plus `score` (1-9), "
                       "`round` and optionally `taster_id` (one row per taster). "
                       "See data/mock_panel.csv.")
            up = st.file_uploader("Panel scores CSV", type="csv", key="panel_upload")
            if up is not None and st.button("Load scores", key="load_scores"):
                real = pd.read_csv(up)
                if {"score", "round"} <= set(real.columns):
                    ss.taste_history = real
                    ss.taste_random = []
                    ss.taste_round = int(real["round"].max()) + 1
                    propose()
                    st.success(f"Loaded {len(real)} rows.")
                else:
                    st.error("The CSV needs `score` and `round` columns.")

        if ss.taste_proposals:
            st.subheader(f"Proposed for round {ss.taste_round + 1}")
            st.dataframe(pd.DataFrame([{
                "Blend": blend_label(bo.result_shares(p)),
                "Cost / serving (KES)": p["cost"]["per_serving_kes"],
                "Predicted score": "—" if p["predicted_score"] is None
                else f"{p['predicted_score']:.1f} ± {p['uncertainty']:.1f}",
            } for p in ss.taste_proposals]), hide_index=True, width="stretch")

        hist = ss.taste_history
        if not hist.empty:
            share_cols = [c for c in hist.columns if c not in bo.HISTORY_META_COLS]
            hist0 = hist.copy()
            hist0[share_cols] = hist0[share_cols].fillna(0.0)
            per_recipe = hist0.groupby(share_cols + ["round"], as_index=False)["score"].mean()
            top = per_recipe.loc[per_recipe["score"].idxmax()]
            st.success(f"**Best so far: {top['score']:.2f} / 9** (round {int(top['round']) + 1}): "
                       f"{blend_label(top[share_cols].to_dict())}")

            best = pd.DataFrame({"Mseto proposals": per_recipe.groupby("round")["score"].max().cummax()})
            if ss.taste_random:
                best["Random picks"] = pd.DataFrame(ss.taste_random).groupby("round")["score"].max().cummax()
            best.index = best.index + 1
            best.index.name = "round"
            st.subheader("Best score so far")
            st.line_chart(best)

            st.subheader("Tasting history")
            view = pd.DataFrame({
                "Round": per_recipe["round"] + 1,
                "Blend": [blend_label(r.to_dict()) for _, r in per_recipe[share_cols].iterrows()],
                "Score (1-9)": per_recipe["score"].round(2),
            })
            st.dataframe(view.style.highlight_max(subset=["Score (1-9)"], color="#c7f0c2"),
                         hide_index=True, width="stretch")
            st.download_button("Download history (CSV)", hist.to_csv(index=False),
                               "mseto_taste_history.csv", "text/csv", key="dl_history")
