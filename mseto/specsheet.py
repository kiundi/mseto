"""Spec sheet generation. Owner: app/LLM workstream.

render_markdown() works without any API key, so the demo never depends on the network.
explain_with_llm() is optional (task A4). The LLM may only rephrase the solver JSON;
it must never calculate or change nutrient numbers.
"""
import json
import os


def render_markdown(result: dict, template: dict) -> str:
    if result["status"] != "optimal":
        return f"## {template['name']}\n\nNo feasible blend.\n\n" + "\n".join(
            f"- {w}" for w in result["warnings"])
    lines = [f"# Product spec: {template['name']}", "",
             f"_{result['data_notice']}_", "", "## Formulation", "",
             "| Ingredient | % of blend |", "|---|---|"]
    lines += [f"| {b['name']} | {b['share'] * 100:.1f}% |" for b in result["blend"]]
    c, p, q = result["cost"], result["per_100g"], result["quality"]
    lines += ["", "## Cost",
              f"- Per kg: KES {c['per_kg_kes']}",
              f"- Per {template['serving_g']} g serving: KES {c['per_serving_kes']}",
              f"- Per 100 g protein: KES {c['per_100g_protein_kes']}",
              "", "## Nutrition per 100 g",
              f"- Energy {p['energy_kcal']:.0f} kcal | Protein {p['protein_g']:.1f} g | "
              f"Fat {p['fat_g']:.1f} g | Fibre {p['fibre_g']:.1f} g",
              f"- Iron {p['iron_mg']:.1f} mg | Zinc {p['zinc_mg']:.1f} mg",
              f"- Estimated DIAAS: {q['diaas_est'] if q['diaas_est'] is not None else 'n/a'}"
              f" (limiting: {q['limiting_amino_acid'] or 'n/a'})",
              f"- Phytate:Zn molar ratio: {q['phytate_zn_molar']}",
              "", "## Constraint check", ""]
    lines += [f"- {'OK' if k['ok'] else 'FAIL'} {k['name']}: {k['value']} ({k['kind']} {k['limit']})"
              for k in result["constraints"]]
    if result["warnings"]:
        lines += ["", "## Warnings", ""] + [f"- {w}" for w in result["warnings"]]
    return "\n".join(lines)


SYSTEM_PROMPT = (
    "You write short product spec notes for Kenyan food SMEs. You receive solver output as JSON. "
    "Explain why this blend was chosen and what the trade-offs are, in plain English (or Kiswahili "
    "if asked). NEVER compute, change or invent any number: quote numbers only exactly as given. "
    "Always state that protein-quality scores are estimates and the product needs lab testing."
)


def explain_with_llm(result: dict, language: str = "English") -> str | None:
    """TODO(A4): call your chosen LLM API with SYSTEM_PROMPT + json.dumps(result).
    Return None when no API key is set so the UI falls back to render_markdown()."""
    if not os.environ.get("LLM_API_KEY"):
        return None
    _ = json.dumps(result)
    raise NotImplementedError("Task A4")
