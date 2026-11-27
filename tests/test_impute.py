"""Amino acid imputation tests (task D6). Remove the xfail mark when impute_amino_acids lands."""
import numpy as np
import pytest

from mseto.data_loader import load_ingredients
from mseto.impute import impute_amino_acids, rows_needing_imputation

HIDDEN = ["bean_flour_precooked", "cowpea_flour_precooked", "green_gram_flour"]


def test_rows_needing_imputation_finds_hidden_values():
    ing = load_ingredients()
    ing.loc[HIDDEN, "lys"] = np.nan
    assert set(ing.index[rows_needing_imputation(ing)]) == set(HIDDEN)


def test_impute_returns_a_copy_with_matching_shapes():
    ing = load_ingredients()
    filled, unc = impute_amino_acids(ing)
    assert filled is not ing and list(unc.index) == list(ing.index)


@pytest.mark.xfail(reason="Task D6: implement impute_amino_acids", strict=False)
def test_imputed_lysine_is_close_and_flagged():
    ing = load_ingredients()
    truth = ing.loc[HIDDEN, "lys"].copy()
    ing.loc[HIDDEN, "lys"] = np.nan
    filled, unc = impute_amino_acids(ing)
    assert not filled.loc[HIDDEN, "lys"].isna().any()
    rel_err = (filled.loc[HIDDEN, "lys"] - truth).abs() / truth
    assert (rel_err <= 0.15).all(), rel_err.to_dict()
    assert filled.loc[HIDDEN, "aa_imputed"].all()
    assert not filled.drop(HIDDEN)["aa_imputed"].any()
    assert unc.loc[HIDDEN, "lys"].notna().all()
