"""Shared contracts. Every workstream imports from here; change it only after the team agrees."""

AMINO_ACIDS = ["his", "ile", "leu", "lys", "saa", "aaa", "thr", "trp", "val"]

NUTRIENTS = ["energy_kcal", "protein_g", "fat_g", "fibre_g", "iron_mg", "zinc_mg",
             "phytate_mg", "tannin_pct"]

REQUIRED_COLUMNS = (
    ["id", "name", "group", "process_variant"]
    + NUTRIENTS
    + AMINO_ACIDS
    + ["ileal_digestibility", "price_kes_per_kg", "prep_minutes", "requires_soaking", "source"]
)

# FAO 2013 amino acid reference patterns, mg per g protein.
# TODO(nutrition): verify every value against the FAO 2013 report (FAO Food & Nutrition Paper 92).
REFERENCE_PATTERNS = {
    "child_6m_3y": {"his": 20, "ile": 32, "leu": 66, "lys": 57, "saa": 27,
                    "aaa": 52, "thr": 31, "trp": 8.5, "val": 43},
    "older_child": {"his": 16, "ile": 30, "leu": 61, "lys": 48, "saa": 23,
                    "aaa": 41, "thr": 25, "trp": 6.6, "val": 40},
}

PHYTATE_MW = 660.0   # g/mol
ZINC_MW = 65.4
IRON_MW = 55.8

# Solver output contract. The UI and spec-sheet code read ONLY this structure,
# so they can be built against examples/sample_result.json before the solver is finished.
RESULT_SCHEMA = {
    "type": "object",
    "required": ["template_id", "status", "blend", "per_100g", "cost", "quality",
                 "constraints", "warnings", "data_notice"],
    "properties": {
        "template_id": {"type": "string"},
        "status": {"enum": ["optimal", "infeasible", "error"]},
        "blend": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "name", "share"],
                "properties": {"id": {"type": "string"}, "name": {"type": "string"},
                               "share": {"type": "number", "minimum": 0, "maximum": 1}},
            },
        },
        "per_100g": {"type": "object", "additionalProperties": {"type": "number"}},
        "cost": {
            "type": "object",
            "required": ["per_kg_kes", "per_serving_kes", "per_100g_protein_kes"],
            "properties": {k: {"type": ["number", "null"]}
                           for k in ["per_kg_kes", "per_serving_kes", "per_100g_protein_kes"]},
        },
        "quality": {
            "type": "object",
            "required": ["diaas_est", "pdcaas_est", "limiting_amino_acid", "phytate_zn_molar"],
            "properties": {
                "diaas_est": {"type": ["number", "null"]},
                "pdcaas_est": {"type": ["number", "null"]},
                "limiting_amino_acid": {"type": ["string", "null"]},
                "phytate_zn_molar": {"type": ["number", "null"]},
            },
        },
        "constraints": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["name", "value", "limit", "kind", "ok"],
                "properties": {"name": {"type": "string"},
                               "value": {"type": ["number", "null"]},
                               "limit": {"type": "number"},
                               "kind": {"enum": ["min", "max"]},
                               "ok": {"type": "boolean"}},
            },
        },
        "warnings": {"type": "array", "items": {"type": "string"}},
        "data_notice": {"type": "string"},
    },
}
