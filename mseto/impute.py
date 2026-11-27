"""ML imputation of missing amino acid values. Owner: data workstream (task D6, MVP).

KFCT 2018 has amino acid profiles for only some foods, and USDA FDC doesn't cover every Kenyan
variety. Instead of leaving gaps (which break DIAAS) or silently copying a "similar" food, we
predict the missing values from foods in the same group, report how uncertain each prediction
is, and flag every imputed row.

Where it runs: inside scripts/build_ingredients.py, AFTER the KFCT/FDC amino acid fill and
BEFORE data/ingredients.csv is written. The committed CSV therefore has no missing numbers, and
tests/test_data_contract.py stays unchanged. The extra boolean column `aa_imputed` is an
optional column (allowed by data/README.md); the uncertainty table can be saved next to the CSV
(e.g. data/aa_uncertainty.csv) and cited in data/SOURCES.md.
"""
import numpy as np
import pandas as pd

from .schema import AMINO_ACIDS

FEATURES = ["energy_kcal", "protein_g", "fat_g", "fibre_g"]   # predictors (plus group)
PROTEIN_THRESHOLD_G = 5.0      # only foods with protein above this need amino acids


def rows_needing_imputation(ing: pd.DataFrame) -> pd.Series:
    """Boolean mask: protein-bearing rows with at least one missing amino acid."""
    return (ing["protein_g"] > PROTEIN_THRESHOLD_G) & ing[AMINO_ACIDS].isna().any(axis=1)


def impute_amino_acids(ing: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (filled_df, uncertainty_df).

    filled_df:      a copy of `ing` with missing amino acids predicted for rows with
                    protein_g > 5, plus a boolean column `aa_imputed` (True where any amino
                    acid in that row was predicted).
    uncertainty_df: same index as `ing`, columns AMINO_ACIDS, holding the prediction's standard
                    deviation (mg/g protein) for imputed cells and NaN elsewhere.

    TODO(D6): implement. Suggested recipe:
      1. mask = rows_needing_imputation(ing).
      2. For each amino acid a, for each row with a missing value:
           training rows = same `group`, protein_g > 5, a is known.
           X = FEATURES standardized (sklearn.preprocessing.StandardScaler fitted on the group).
           Model: sklearn.neighbors.KNeighborsRegressor(n_neighbors=3, weights="distance"),
           with uncertainty = std of the neighbours' values. Or GaussianProcessRegressor with
           return_std=True. If the group has fewer than 2 known rows, fall back to all
           protein foods and widen the uncertainty.
      3. Fill only NaN cells, never overwrite measured values. Set aa_imputed per row.
      4. Record "imputed (D6, KNN on group proximates)" in the row's `source` or `notes`.
    A sanity check on the sample data: KNN with k=3 on group proximates predicts hidden legume
    lysine within ~5%. Done when tests/test_impute.py passes without xfail.
    """
    uncertainty = pd.DataFrame(np.nan, index=ing.index, columns=AMINO_ACIDS)
    return ing.copy(), uncertainty
