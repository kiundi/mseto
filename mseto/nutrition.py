"""Post-hoc scoring of a finished blend. Owner: optimization workstream (task O2/O3).

These functions take a blend and the ingredient table and return a number. They are separate
from the solver, so they can be tested against hand calculations on their own.
"""
import pandas as pd

from .schema import AMINO_ACIDS, IRON_MW, PHYTATE_MW, REFERENCE_PATTERNS, ZINC_MW


def blend_per_100g(shares: dict[str, float], ing: pd.DataFrame, col: str) -> float:
    return sum(share * float(ing.loc[i, col]) for i, share in shares.items())


def estimate_diaas(shares: dict[str, float], ing: pd.DataFrame,
                   pattern: str = "older_child") -> tuple[float | None, str | None]:
    """Return (estimated DIAAS as a 0-1+ ratio, limiting amino acid).

    TODO(O2): implement.
      For each amino acid a:
        digestible_a = sum_i share_i * protein_i * aa_i[a] * digestibility_i   (mg per 100 g blend)
        protein      = sum_i share_i * protein_i                               (g per 100 g blend)
        ratio_a      = (digestible_a / protein) / REFERENCE_PATTERNS[pattern][a]
      DIAAS = min_a ratio_a; limiting amino acid = argmin.
    Write the test first: a 100% bean blend should be limited by 'saa'.
    """
    _ = (AMINO_ACIDS, REFERENCE_PATTERNS)
    return None, None


def estimate_pdcaas(shares: dict[str, float], ing: pd.DataFrame,
                    pattern: str = "older_child") -> float | None:
    """TODO(O2): like DIAAS, but truncate at 1.0. Optional for the MVP."""
    return None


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
