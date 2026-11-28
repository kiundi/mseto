"""Plain-language brief -> product template. Owner: app/LLM workstream (task A4, MVP).

An SME types something like "cheap uji for nursery kids, under 10 bob a cup, no soy". We turn it
into (base template id, patch), validate the patch against a strict allowlist, and apply it to
the base template. The solver then does all the nutrition maths.

Safety rules:
  - The LLM (when ANTHROPIC_API_KEY or LLM_API_KEY is set) may only return a JSON patch with ALLOWED_KEYS. It never
    produces nutrient values for ingredients, and every number is bounds-checked.
  - Without a key, or if the LLM output fails validation, we use parse_brief_rules(), a
    deterministic regex parser, so the demo never depends on the network.
"""
import copy
import json
import re

from .data_loader import list_templates, load_ingredients, load_template
from .schema import NUTRIENTS


class BriefError(ValueError):
    """Raised when a patch contains unknown keys or out-of-bounds values."""


# Numeric bounds are sanity limits, not nutrition targets. They stop typos and LLM inventions.
NUTRIENT_BOUNDS = {
    "energy_kcal": (0, 900), "protein_g": (0, 60), "fat_g": (0, 60), "fibre_g": (0, 30),
    "iron_mg": (0, 100), "zinc_mg": (0, 100), "phytate_mg": (0, 5000), "tannin_pct": (0, 5),
}
TRACK3_KEYS = {"no_soaking": bool, "max_prep_minutes": (0, 240), "carrier": str}
ALLOWED_KEYS = {
    "serving_g": (10, 200),                     # g dry flour per serving
    "max_cost_per_serving_kes": (0.5, 100),     # KES
    "nutrients_per_100g": NUTRIENT_BOUNDS,      # {nutrient: {"min": x, "max": y}}
    "ingredient_limits": (0, 1),                # {ingredient_id: {"min": share, "max": share}}
    "exclude_ingredients": list,                # [ingredient_id, ...]
    "track3": TRACK3_KEYS,
}

INFANT_PATTERN = re.compile(
    r"\b(nursery|toddlers?|infants?|bab(?:y|ies)|weaning|under[- ]?(?:2|two)s?)\b"
    r"|\b6\s*[-–to]+\s*23\s*m(?:onths?|o)?\b", re.I)
_CURRENCY_AFTER = r"(?:bob|kes|ksh|kshs|shillings?|shs?|/-|/=)"
_CURRENCY_BEFORE = r"(?:kes|ksh|kshs|sh)\.?"
_LIMIT_WORDS = r"(?:under|below|less than|at most|max(?:imum)?|not more than|cheaper than|within|<)"
COST_PATTERN = re.compile(
    rf"{_LIMIT_WORDS}\s*(?:{_CURRENCY_BEFORE}\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*{_CURRENCY_AFTER})",
    re.I)
EXCLUDE_PATTERN = re.compile(r"\b(?:no|without|exclude|excluding|free of)\s+([a-z][a-z\- ]*)", re.I)

_GENERIC_WORDS = {"flour", "raw", "dry", "whole", "precooked", "roasted", "toasted", "fermented",
                  "sifted", "full", "fat", "full-fat", "fe", "zn", "fe/zn", "and"}
_FILLER_WORDS = {"added", "extra", "more", "any"}
_SYNONYMS = {"peanut": "groundnut", "soya": "soy", "corn": "maize", "mung": "green gram",
             "ndengu": "green gram", "mbaazi": "pigeon pea", "njugu": "groundnut",
             "sukari": "sugar", "mafuta": "oil", "maharagwe": "bean", "wimbi": "millet",
             "mtama": "sorghum", "mahindi": "maize"}


# ---------------------------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------------------------
def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _check_range(path, v, lo, hi, errors):
    if not _is_number(v):
        errors.append(f"{path} must be a number, got {v!r}")
    elif not lo <= v <= hi:
        errors.append(f"{path}={v} is outside the allowed range [{lo}, {hi}]")


def _check_min_max(path, spec, lo, hi, errors):
    if not isinstance(spec, dict) or not spec or set(spec) - {"min", "max"}:
        errors.append(f"{path} must be a dict with only 'min' and/or 'max', got {spec!r}")
        return
    for k, v in spec.items():
        _check_range(f"{path}.{k}", v, lo, hi, errors)
    if _is_number(spec.get("min")) and _is_number(spec.get("max")) and spec["min"] > spec["max"]:
        errors.append(f"{path}: min {spec['min']} is greater than max {spec['max']}")


def validate_patch(patch, ingredient_ids=None):
    """Return `patch` unchanged if it is valid; otherwise raise BriefError listing every problem.

    ingredient_ids: optional collection of known ids. When given, unknown ids in
    ingredient_limits / exclude_ingredients are rejected (always pass it for LLM output).
    """
    if not isinstance(patch, dict):
        raise BriefError(f"patch must be a dict, got {type(patch).__name__}")
    errors = []
    known = set(ingredient_ids) if ingredient_ids is not None else None
    for key, value in patch.items():
        if key not in ALLOWED_KEYS:
            errors.append(f"unknown key {key!r} (allowed: {sorted(ALLOWED_KEYS)})")
        elif key in ("serving_g", "max_cost_per_serving_kes"):
            _check_range(key, value, *ALLOWED_KEYS[key], errors)
        elif key == "nutrients_per_100g":
            if not isinstance(value, dict):
                errors.append("nutrients_per_100g must be a dict")
                continue
            for nut, spec in value.items():
                if nut not in NUTRIENT_BOUNDS:
                    errors.append(f"unknown nutrient {nut!r} (allowed: {NUTRIENTS})")
                else:
                    _check_min_max(f"nutrients_per_100g.{nut}", spec, *NUTRIENT_BOUNDS[nut], errors)
        elif key == "ingredient_limits":
            if not isinstance(value, dict):
                errors.append("ingredient_limits must be a dict")
                continue
            for i, spec in value.items():
                if known is not None and i not in known:
                    errors.append(f"ingredient_limits: unknown ingredient {i!r}")
                _check_min_max(f"ingredient_limits.{i}", spec, 0, 1, errors)
        elif key == "exclude_ingredients":
            if not isinstance(value, list) or not all(isinstance(i, str) for i in value):
                errors.append("exclude_ingredients must be a list of ingredient ids")
            elif known is not None:
                errors += [f"exclude_ingredients: unknown ingredient {i!r}"
                           for i in value if i not in known]
        elif key == "track3":
            if not isinstance(value, dict):
                errors.append("track3 must be a dict")
                continue
            for k, v in value.items():
                rule = TRACK3_KEYS.get(k)
                if rule is None:
                    errors.append(f"unknown track3 key {k!r} (allowed: {sorted(TRACK3_KEYS)})")
                elif isinstance(rule, tuple):
                    _check_range(f"track3.{k}", v, *rule, errors)
                elif not isinstance(v, rule):
                    errors.append(f"track3.{k} must be {rule.__name__}, got {v!r}")
    if errors:
        raise BriefError("; ".join(errors))
    return patch


def apply_patch(template, patch):
    """Return a new template with the (validated) patch merged in. Nested dicts merge per key;
    exclude_ingredients is unioned with any list already in the template."""
    t = copy.deepcopy(template)
    for key, value in patch.items():
        if key in ("nutrients_per_100g", "ingredient_limits", "track3"):
            merged = t.get(key, {}) or {}
            for k, v in value.items():
                merged[k] = {**merged.get(k, {}), **v} if isinstance(v, dict) else v
            t[key] = merged
        elif key == "exclude_ingredients":
            t[key] = sorted(set(t.get(key) or []) | set(value))
        else:
            t[key] = value
    return t


# ---------------------------------------------------------------------------------------------
# Deterministic fallback parser
# ---------------------------------------------------------------------------------------------
def _singular(word):
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _aliases(ing):
    """{alias phrase: set of ingredient ids}, built from ids and names (minus generic words)."""
    out = {}
    for i, name in zip(ing.index, ing["name"]):
        words = [_singular(w) for w in re.findall(r"[a-z/\-]+", f"{name}".lower())
                 if w not in _GENERIC_WORDS]
        words += [_singular(w) for w in i.split("_") if w not in _GENERIC_WORDS]
        phrases = set(words) | {f"{a} {b}" for a, b in zip(words, words[1:])}
        for p in phrases:
            out.setdefault(p, set()).add(i)
    return out


def match_ingredients(phrase, ing):
    """Ingredient ids that a short phrase like 'soy', 'beans' or 'green gram' refers to."""
    aliases = _aliases(ing)
    words = [_singular(w) for w in re.findall(r"[a-z]+", phrase.lower())]
    words = [w for w in words if w not in _FILLER_WORDS]
    if not words:
        return set()
    words = _SYNONYMS.get(words[0], words[0]).split() + words[1:]
    for p in ([f"{words[0]} {words[1]}"] if len(words) > 1 else []) + [words[0]]:
        if p in aliases:
            return aliases[p]
    return set()


def parse_brief_rules(text, ing=None):
    """Deterministic brief parser (no network). Returns (base_template_id, validated patch).

      "under 8 bob a cup" / "below KES 10" / "less than 12 shillings" -> max_cost_per_serving_kes
      "no soy" / "without groundnuts" / "no sugar"                     -> exclude_ingredients
      "no soaking"                                                     -> track3.no_soaking = True
      "nursery", "toddler", "infant", "baby", "6-23 months"            -> complementary_6_23m
      anything else                                                    -> school_uji
    """
    ing = load_ingredients() if ing is None else ing
    base = "complementary_6_23m" if INFANT_PATTERN.search(text) else "school_uji"
    if base not in list_templates():
        base = "school_uji"

    patch = {}
    m = COST_PATTERN.search(text)
    if m:
        patch["max_cost_per_serving_kes"] = float(m.group(1) or m.group(2))

    excluded = set()
    for m in EXCLUDE_PATTERN.finditer(text):
        phrase = re.split(r"[,.;]| and | or | but ", m.group(1))[0].strip()
        if re.match(r"soak", phrase, re.I):
            patch["track3"] = {"no_soaking": True}
            continue
        excluded |= match_ingredients(phrase, ing)
    if excluded:
        patch["exclude_ingredients"] = sorted(excluded)
    return base, validate_patch(patch, ing.index)


# ---------------------------------------------------------------------------------------------
# LLM path
# ---------------------------------------------------------------------------------------------
BRIEF_SYSTEM_PROMPT = (
    "You convert a Kenyan food SME's product brief into a JSON patch for a blend optimizer. "
    "Reply with ONLY a JSON object: {\"base_template_id\": <one of TEMPLATES>, \"patch\": {...}}. "
    "Allowed patch keys: serving_g (g), max_cost_per_serving_kes (KES), "
    "nutrients_per_100g ({nutrient: {min/max}} for nutrients in NUTRIENTS), "
    "ingredient_limits ({ingredient_id: {min/max share 0-1}}), "
    "exclude_ingredients ([ingredient_id]), track3 ({no_soaking, max_prep_minutes, carrier}). "
    "Use only ingredient ids from INGREDIENTS. NEVER state nutrient contents of ingredients and "
    "never invent targets the brief does not ask for; leave a key out if unsure. 'bob' = KES."
)


def _strip_fences(raw):
    raw = raw.strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", raw, re.S)
    return m.group(1) if m else raw


def _llm_patch(text, client, ing):
    """Get (base_template_id, validated patch) from the LLM.

    `client` is any object with .complete(system, user) -> str (see mseto/llm.py). The model
    sees the allowed keys, templates, nutrients and ingredient ids, and must return ONLY JSON.
    Anything unparseable or outside the allowlist raises, and brief_to_template falls back to
    the rules parser.
    """
    ingredients = "; ".join(f"{i} ({n})" for i, n in zip(ing.index, ing["name"]))
    system = (BRIEF_SYSTEM_PROMPT
              + f"\nTEMPLATES: {list_templates()}\nNUTRIENTS: {NUTRIENTS}\nINGREDIENTS: {ingredients}")
    data = json.loads(_strip_fences(client.complete(system, text)))
    if not isinstance(data, dict):
        raise BriefError("LLM reply is not a JSON object")
    base = data.get("base_template_id")
    if base not in list_templates():
        raise BriefError(f"unknown base_template_id {base!r}")
    return base, validate_patch(data.get("patch") or {}, ing.index)


def make_llm_client():
    """A Claude adapter when ANTHROPIC_API_KEY or LLM_API_KEY is set, else None."""
    from .llm import make_client
    return make_client()


def brief_to_template(text, ing=None, client=None):
    """Turn a brief into a template dict ready for solver.solve().

    Uses the LLM when a client is given or LLM_API_KEY is set, and falls back to
    parse_brief_rules on any failure. The returned template carries a "brief" key
    ({"text", "source": "llm"|"rules", "base_template_id", "patch", "note"}) for the UI;
    the solver ignores it.
    """
    ing = load_ingredients() if ing is None else ing
    note = None
    source, base, patch = "rules", None, None
    if client is None:
        client = make_llm_client()
    if client is not None:
        try:
            base, patch = _llm_patch(text, client, ing)
            source = "llm"
        except Exception as e:   # noqa: BLE001 - any LLM problem falls back to the rules
            note = f"LLM brief parsing unavailable ({type(e).__name__}); used the rules parser."
    if patch is None:
        base, patch = parse_brief_rules(text, ing)
    template = apply_patch(load_template(base), patch)
    template["brief"] = {"text": text, "source": source, "base_template_id": base,
                         "patch": patch, "note": note}
    return template
