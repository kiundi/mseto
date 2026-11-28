"""Data workstream (D4, D5): dated price table and county switching."""
import pandas as pd
import pytest

from mseto.data_loader import DATA_DIR, list_counties, load_ingredients, load_prices

pytestmark = pytest.mark.skipif(not (DATA_DIR / "prices.csv").exists(), reason="no prices.csv yet")


def test_price_table_has_required_columns_and_dates():
    p = load_prices()
    for col in ["id", "county", "market", "price_kes_per_kg", "date", "source"]:
        assert col in p.columns
    assert (p["price_kes_per_kg"] > 0).all()
    pd.to_datetime(p["date"])                       # every row is dated
    assert p["source"].astype(str).str.len().gt(0).all()


def test_nairobi_is_complete():
    ing = load_ingredients()
    assert set(ing.index) <= set(load_prices("Nairobi").index)


def test_at_least_three_counties_and_switching_changes_prices():
    counties = list_counties()
    assert "Nairobi" in counties and len(counties) >= 3
    a = load_ingredients(county=counties[0])["price_kes_per_kg"]
    b = load_ingredients(county=counties[1])["price_kes_per_kg"]
    assert (a != b).any()


def test_unknown_county_is_rejected():
    with pytest.raises(ValueError):
        load_prices("Atlantis")
