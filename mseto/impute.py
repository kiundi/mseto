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

    Method: for each amino acid, a distance-weighted k-nearest-neighbour regression
    (k = 3) on standardized FEATURES, trained on foods of the same `group` with protein above
    the threshold and a measured value. Uncertainty is the standard deviation of the
    neighbours' values. If the group has fewer than 2 such foods, all protein foods are used.
    Measured values are never overwritten.
    """
    from sklearn.neighbors import KNeighborsRegressor
    from sklearn.preprocessing import StandardScaler

    filled = ing.copy()
    uncertainty = pd.DataFrame(np.nan, index=ing.index, columns=AMINO_ACIDS)
    mask = rows_needing_imputation(ing)
    filled["aa_imputed"] = False
    if not mask.any():
        return filled, uncertainty

    protein_foods = ing["protein_g"] > PROTEIN_THRESHOLD_G
    for i in ing.index[mask]:
        for a in AMINO_ACIDS:
            if pd.notna(ing.loc[i, a]):
                continue
            known = protein_foods & ing[a].notna() & (ing["group"] == ing.loc[i, "group"])
            if known.sum() < 2:
                known = protein_foods & ing[a].notna()
            train = ing[known]
            scaler = StandardScaler().fit(train[FEATURES])
            k = min(3, len(train))
            model = KNeighborsRegressor(n_neighbors=k, weights="distance")
            model.fit(scaler.transform(train[FEATURES]), train[a])
            x = scaler.transform(ing.loc[[i], FEATURES])
            filled.loc[i, a] = float(model.predict(x)[0])
            _, idx = model.kneighbors(x)
            uncertainty.loc[i, a] = float(train[a].iloc[idx[0]].std(ddof=0))
        filled.loc[i, "aa_imputed"] = True
        note = "amino acids imputed (D6: KNN on group proximates)"
        if "notes" in filled.columns:
            prev = filled.loc[i, "notes"]
            filled.loc[i, "notes"] = note if pd.isna(prev) or not str(prev) else f"{prev}; {note}"
    return filled, uncertainty
