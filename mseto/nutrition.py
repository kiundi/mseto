"""Post-hoc scoring of a finished blend. Owner: optimization workstream (task O2/O3).

These functions take a blend and the ingredient table and return a number. They are separate
from the solver, so they can be tested against hand calculations on their own.
"""
import pandas as pd

from .schema import AMINO_ACIDS, IRON_MW, PHYTATE_MW, REFERENCE_PATTERNS, ZINC_MW


def blend_per_100g(shares: dict[str, float], ing: pd.DataFrame, col: str) -> float:
    return sum(share * float(ing.loc[i, col]) for i, share in shares.items())


def amino_acid_ratios(shares: dict[str, float], ing: pd.DataFrame,
                      pattern: str = "older_child", digestible: bool = True) -> dict[str, float] | None:
    """Per amino acid: (mg of [digestible] amino acid per g of blend protein) / reference.

    digestible_a = sum_i share_i * protein_i * aa_i[a] * digestibility_i   (mg per 100 g blend)
    protein      = sum_i share_i * protein_i                               (g per 100 g blend)
    ratio_a      = (digestible_a / protein) / REFERENCE_PATTERNS[pattern][a]
    Returns None when the blend has no protein.
    """
    ref = REFERENCE_PATTERNS[pattern]
    protein = sum(s * float(ing.loc[i, "protein_g"]) for i, s in shares.items())
    if protein <= 0:
        return None
    out = {}
    for a in AMINO_ACIDS:
        total = 0.0
        for i, s in shares.items():
            dig = float(ing.loc[i, "ileal_digestibility"]) if digestible else 1.0
            total += s * float(ing.loc[i, "protein_g"]) * float(ing.loc[i, a]) * dig
        out[a] = (total / protein) / ref[a]
    return out


def estimate_diaas(shares: dict[str, float], ing: pd.DataFrame,
                   pattern: str = "older_child") -> tuple[float | None, str | None]:
    """Return (estimated DIAAS as a 0-1+ ratio, limiting amino acid).

    DIAAS = min_a ratio_a (see amino_acid_ratios); limiting amino acid = argmin. Uses one
    ileal digestibility coefficient per food (not per amino acid), so it is an ESTIMATE.
    """
    ratios = amino_acid_ratios(shares, ing, pattern)
    if ratios is None:
        return None, None
    limiting = min(ratios, key=ratios.get)
    return round(ratios[limiting], 3), limiting


def estimate_pdcaas(shares: dict[str, float], ing: pd.DataFrame,
                    pattern: str = "older_child") -> float | None:
    """PDCAAS estimate: (limiting amino acid score, undigested) x protein-weighted digestibility,
    truncated at 1.0. Uses the ileal coefficient as a stand-in for faecal digestibility."""
    ratios = amino_acid_ratios(shares, ing, pattern, digestible=False)
    if ratios is None:
        return None
    protein = sum(s * float(ing.loc[i, "protein_g"]) for i, s in shares.items())
    dig = sum(s * float(ing.loc[i, "protein_g"]) * float(ing.loc[i, "ileal_digestibility"])
              for i, s in shares.items()) / protein
    return round(min(1.0, min(ratios.values()) * dig), 3)


def phytate_zn_molar(shares: dict[str, float], ing: pd.DataFrame) -> float | None:
    """Phytate:zinc molar ratio of the blend. Below 15 means acceptable zinc absorption."""
    zn = blend_per_100g(shares, ing, "zinc_mg") / ZINC_MW
    if zn == 0:
        return None
    return (blend_per_100g(shares, ing, "phytate_mg") / PHYTATE_MW) / zn


def phytate_fe_molar(shares: dict[str, float], ing: pd.DataFrame) -> float | None:
    fe = blend_per_100g(shares, ing, "iron_mg") / IRON_MW
    if fe == 0:
        return None
    return (blend_per_100g(shares, ing, "phytate_mg") / PHYTATE_MW) / fe
