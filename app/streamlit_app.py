"""Mseto demo UI. Owner: app workstream.  Run:  streamlit run app/streamlit_app.py"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mseto import bo, brief, specsheet  # noqa: E402
from mseto.data_loader import list_templates, load_ingredients, load_template  # noqa: E402
from mseto.solver import pareto, solve  # noqa: E402

st.set_page_config(page_title="Mseto", layout="wide")
st.title("Mseto: design an affordable protein blend")

ing = load_ingredients()

# --- Sidebar: brief -> template ------------------------------------------------------------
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

st.sidebar.subheader("Price shock")
shock_item = st.sidebar.selectbox("Ingredient", ["(none)"] + list(ing.index))
shock = st.sidebar.slider("Price change %", -50, 100, 0)
multipliers = {shock_item: 1 + shock / 100} if shock_item != "(none)" else None

result = solve(ing, template, {"no_soaking": no_soak, "max_prep_minutes": max_prep}, multipliers)
st.caption(result["data_notice"])

designer_tab, taste_tab = st.tabs(["Blend designer", "Taste-test loop"])


def blend_label(shares, top=4):
    items = sorted(((s, i) for i, s in shares.items() if s > 0.005), reverse=True)[:top]
    return ", ".join(f"{ing.loc[i, 'name']} {s * 100:.0f}%" for s, i in items)


# --- Tab 1: optimizer ------------------------------------------------------------------------
with designer_tab:
    if result["status"] != "optimal":
        st.error(" ".join(result["warnings"]))
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Cost / serving", f"KES {result['cost']['per_serving_kes']}")
        c2.metric("Protein / 100 g", f"{result['per_100g']['protein_g']:.1f} g")
        c3.metric("Est. DIAAS", result["quality"]["diaas_est"] or "n/a")
        c4.metric("Phytate:Zn", result["quality"]["phytate_zn_molar"])

        left, right = st.columns(2)
        with left:
            st.subheader("Blend")
            st.bar_chart(pd.DataFrame(result["blend"]).set_index("name")["share"])
        with right:
            st.subheader("Constraint check")
            st.dataframe(pd.DataFrame(result["constraints"]), hide_index=True)

        # TODO(A2): replace with a proper cost-vs-quality Pareto chart (plotly) once O5 lands.
        st.subheader("Cost vs protein trade-off")
        front = [r for r in pareto(ing, template) if r["status"] == "optimal"]
        st.line_chart(pd.DataFrame([{"protein_g": r["per_100g"]["protein_g"],
                                     "cost_per_serving": r["cost"]["per_serving_kes"]}
                                    for r in front]).set_index("protein_g"))

        st.subheader("Spec sheet")
        st.markdown(specsheet.explain_with_llm(result) or specsheet.render_markdown(result, template))
        for w in result["warnings"]:
            st.warning(w)


# --- Tab 2: taste-test loop (Bayesian optimization) -------------------------------------------
@st.cache_data(show_spinner="Finding optimizer-approved blends...")
def cached_candidates(ing_df, template_json):
    return bo.feasible_candidates(ing_df, json.loads(template_json))


with taste_tab:
    # TODO(A7): polish: per-round colours, highlight the current best, export history as CSV,
    # a "load real panel scores" uploader (data/mock_panel.csv format).
    st.info("Scores come from a **synthetic** taste panel (`mseto.bo.simulate_panel`) until a "
            "real panel runs (task P4). Every proposed blend already passes the optimizer's "
            "nutrition and price checks.")
    template_json = json.dumps({k: v for k, v in template.items() if k != "brief"},
                               sort_keys=True, default=str)
    ss = st.session_state
    if ss.get("taste_key") != template_json:          # new product -> start a fresh loop
        ss.taste_key = template_json
        ss.taste_history = pd.DataFrame()
        ss.taste_random = []
        ss.taste_proposals = []
        ss.taste_round = 0

    candidates = cached_candidates(ing, template_json)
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
        if b2.button("Simulate a panel round", key="simulate_round"):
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

        if ss.taste_proposals:
            st.subheader(f"Proposed for round {ss.taste_round + 1}")
            st.dataframe(pd.DataFrame([{
                "blend": blend_label(bo.result_shares(p)),
                "cost / serving (KES)": p["cost"]["per_serving_kes"],
                "predicted score": p["predicted_score"],
                "uncertainty": p["uncertainty"],
            } for p in ss.taste_proposals]), hide_index=True)

        hist = ss.taste_history
        if not hist.empty:
            st.subheader("Tasting history")
            share_cols = [c for c in hist.columns if c not in bo.HISTORY_META_COLS]
            view = pd.DataFrame({
                "round": hist["round"] + 1,
                "blend": [blend_label(r.dropna().to_dict()) for _, r in hist[share_cols].iterrows()],
                "score (1-9)": hist["score"],
            })
            st.dataframe(view, hide_index=True)

            best = pd.DataFrame({
                "Mseto proposals": hist.groupby("round")["score"].max().cummax(),
                "Random picks": pd.DataFrame(ss.taste_random).groupby("round")["score"].max().cummax(),
            })
            best.index = best.index + 1
            best.index.name = "round"
            st.subheader("Best score so far")
            st.line_chart(best)
            top = hist.loc[hist["score"].idxmax()]
            st.success(f"Best so far: **{top['score']:.2f}** / 9 in round {int(top['round']) + 1}: "
                       f"{blend_label(top[share_cols].dropna().to_dict())}")
