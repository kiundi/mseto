"""Mseto demo UI. Owner: app workstream.  Run:  streamlit run app/streamlit_app.py"""
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mseto import specsheet  # noqa: E402
from mseto.data_loader import list_templates, load_ingredients, load_template  # noqa: E402
from mseto.solver import pareto, solve  # noqa: E402

st.set_page_config(page_title="Mseto", layout="wide")
st.title("Mseto: design an affordable protein blend")

ing = load_ingredients()
template_id = st.sidebar.selectbox("Product template", list_templates())
template = load_template(template_id)

st.sidebar.subheader("Track 3 adoption rules")
t3 = template.get("track3", {})
no_soak = st.sidebar.toggle("No soaking", value=t3.get("no_soaking", False))
max_prep = st.sidebar.slider("Max prep minutes", 5, 180, t3.get("max_prep_minutes", 20))
template["max_cost_per_serving_kes"] = st.sidebar.number_input(
    "Max cost per serving (KES)", 1.0, 50.0, float(template["max_cost_per_serving_kes"]))

st.sidebar.subheader("Price shock")
shock_item = st.sidebar.selectbox("Ingredient", ["(none)"] + list(ing.index))
shock = st.sidebar.slider("Price change %", -50, 100, 0)
multipliers = {shock_item: 1 + shock / 100} if shock_item != "(none)" else None

result = solve(ing, template, {"no_soaking": no_soak, "max_prep_minutes": max_prep}, multipliers)
st.caption(result["data_notice"])

if result["status"] != "optimal":
    st.error(" ".join(result["warnings"]))
    st.stop()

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
                             "cost_per_serving": r["cost"]["per_serving_kes"]} for r in front])
              .set_index("protein_g"))

st.subheader("Spec sheet")
st.markdown(specsheet.explain_with_llm(result) or specsheet.render_markdown(result, template))
for w in result["warnings"]:
    st.warning(w)
