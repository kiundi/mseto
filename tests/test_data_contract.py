"""Data workstream: these must pass for any ingredients CSV you commit."""
import pytest

from mseto.data_loader import DATA_DIR, load_ingredients
from mseto.schema import AMINO_ACIDS

CSV_FILES = [p for p in [DATA_DIR / "ingredients_sample.csv", DATA_DIR / "ingredients.csv"] if p.exists()]


@pytest.fixture(params=CSV_FILES, ids=lambda p: p.name)
def ing(request):
    return load_ingredients(request.param)


def test_ids_unique(ing):
    assert ing["id"].is_unique


def test_no_missing_numbers(ing):
    numeric = ing.select_dtypes("number")
    assert not numeric.isna().any().any(), numeric.columns[numeric.isna().any()].tolist()


def test_values_in_plausible_ranges(ing):
    assert ing["protein_g"].between(0, 100).all()
    assert ing["fat_g"].between(0, 100).all()
    assert ing["energy_kcal"].between(0, 900).all()
    assert ing["ileal_digestibility"].between(0, 1).all()
    assert (ing["price_kes_per_kg"] >= 0).all()


def test_proximates_sum_below_100g(ing):
    assert (ing["protein_g"] + ing["fat_g"] + ing["fibre_g"] <= 100.5).all()


def test_protein_foods_have_amino_acids(ing):
    has_protein = ing[ing["protein_g"] > 5]
    assert (has_protein[AMINO_ACIDS] > 0).all().all()


def test_every_row_has_a_source(ing):
    assert ing["source"].astype(str).str.len().gt(0).all()
