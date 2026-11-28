"""Amino acid imputation tests (task D6)."""
import numpy as np
from mseto.data_loader import DATA_DIR, load_ingredients
from mseto.impute import impute_amino_acids, rows_needing_imputation

HIDDEN = ["bean_flour_precooked", "cowpea_flour_precooked", "green_gram_flour"]


def test_rows_needing_imputation_finds_hidden_values():
    ing = load_ingredients(DATA_DIR / "ingredients_sample.csv")
    ing.loc[HIDDEN, "lys"] = np.nan
    assert set(ing.index[rows_needing_imputation(ing)]) == set(HIDDEN)


def test_impute_returns_a_copy_with_matching_shapes():
    ing = load_ingredients(DATA_DIR / "ingredients_sample.csv")
    filled, unc = impute_amino_acids(ing)
    assert filled is not ing and list(unc.index) == list(ing.index)


def test_imputed_lysine_is_close_and_flagged():
    ing = load_ingredients(DATA_DIR / "ingredients_sample.csv")
    truth = ing.loc[HIDDEN, "lys"].copy()
    ing.loc[HIDDEN, "lys"] = np.nan
    filled, unc = impute_amino_acids(ing)
    assert not filled.loc[HIDDEN, "lys"].isna().any()
    rel_err = (filled.loc[HIDDEN, "lys"] - truth).abs() / truth
    assert (rel_err <= 0.15).all(), rel_err.to_dict()
    assert filled.loc[HIDDEN, "aa_imputed"].all()
    assert not filled.drop(HIDDEN)["aa_imputed"].any()
    assert unc.loc[HIDDEN, "lys"].notna().all()


def test_measured_values_are_never_overwritten():
    ing = load_ingredients(DATA_DIR / "ingredients_sample.csv")
    ing.loc[HIDDEN, "lys"] = np.nan
    filled, _ = impute_amino_acids(ing)
    others = [i for i in ing.index if i not in HIDDEN]
    assert (filled.loc[others, "lys"] == ing.loc[others, "lys"]).all()
