"""O1: the solver's arithmetic matches a hand calculation of a 70:30 maize:bean blend.

The numbers below were worked by hand from data/ingredients_sample.csv (placeholder values,
pinned here so the test does not change when real data lands). The same calculation, with live
formulas, is in docs/hand_calc_maize_bean.xlsx.

  protein  = 0.7*8.1  + 0.3*21.5 = 12.12 g/100 g
  energy   = 0.7*362  + 0.3*340  = 355.4 kcal/100 g
  fat      = 0.7*3.6  + 0.3*1.5  = 2.97 g/100 g
  cost/kg  = 0.7*75   + 0.3*230  = 121.5 KES;  per 50 g serving = 6.075 KES
  lysine (digestible) = 0.7*8.1*28*0.85 + 0.3*21.5*68*0.82 = 494.598 mg/100 g
           -> 494.598 / 12.12 = 40.81 mg/g protein -> / 48 (older child) = 0.850  (limiting)
  SAA      = (0.7*8.1*40*0.85 + 0.3*21.5*24*0.82) / 12.12 / 23 = 1.147
"""
import pytest

from mseto import nutrition
from mseto.data_loader import DATA_DIR, load_ingredients, load_template
from mseto.solver import build_result

SHARES = {"maize_flour": 0.7, "bean_flour_precooked": 0.3}


@pytest.fixture(scope="module")
def sample():
    return load_ingredients(DATA_DIR / "ingredients_sample.csv")


def test_blend_matches_hand_calculation(sample):
    r = build_result(SHARES, sample, load_template("school_uji"))
    assert r["per_100g"]["protein_g"] == pytest.approx(12.12, abs=1e-3)
    assert r["per_100g"]["energy_kcal"] == pytest.approx(355.4, abs=1e-3)
    assert r["per_100g"]["fat_g"] == pytest.approx(2.97, abs=1e-3)
    assert r["cost"]["per_kg_kes"] == pytest.approx(121.5, abs=0.01)
    assert r["cost"]["per_serving_kes"] == pytest.approx(6.08, abs=0.01)
    assert r["quality"]["diaas_est"] == pytest.approx(0.850, abs=1e-3)
    assert r["quality"]["limiting_amino_acid"] == "lys"


def test_amino_acid_ratios_match_hand_calculation(sample):
    ratios = nutrition.amino_acid_ratios(SHARES, sample, "older_child")
    assert ratios["lys"] == pytest.approx(494.598 / 12.12 / 48, rel=1e-6)
    assert ratios["saa"] == pytest.approx(1.147, abs=1e-3)
