"""Taste-learning loop tests (task O7)."""
import numpy as np
import pandas as pd
import pytest

from mseto import bo
from mseto.data_loader import list_templates, load_ingredients, load_template
from mseto.solver import build_result

NOT_YET_ENFORCED = ()   # every result check is now an LP constraint (O2, O3 done)


@pytest.fixture(scope="module")
def ing():
    return load_ingredients()


@pytest.mark.parametrize("tid", list_templates())
def test_candidates_satisfy_all_lp_constraints(ing, tid):
    t = load_template(tid)
    cands = bo.feasible_candidates(ing, t, n=60, seed=1)
    assert len(cands) >= 20
    for shares in cands:
        assert abs(sum(shares.values()) - 1) < 1e-6
        for i, lim in t.get("ingredient_limits", {}).items():
            assert shares.get(i, 0) <= lim.get("max", 1) + 1e-6
            assert shares.get(i, 0) >= lim.get("min", 0) - 1e-6
        for c in build_result(shares, ing, t)["constraints"]:
            if c["name"] not in NOT_YET_ENFORCED:
                assert c["ok"], (shares, c)


def test_candidates_respect_exclusions(ing):
    t = load_template("school_uji")
    t["exclude_ingredients"] = ["soy_flour_toasted"]
    assert all("soy_flour_toasted" not in s for s in bo.feasible_candidates(ing, t, n=40))


def test_simulate_panel_is_deterministic(ing):
    shares = {"maize_flour": 0.7, "bean_flour_precooked": 0.3}
    a = bo.simulate_panel(shares, ing, np.random.default_rng(42))
    b = bo.simulate_panel(shares, ing, np.random.default_rng(42))
    assert a == b and 1 <= a <= 9
    assert bo.simulate_panel(shares, ing, 42) == a


def test_synthetic_taster_preferences_are_sensible(ing):
    like = bo.taste_liking
    assert like({"maize_flour": 0.7, "bean_flour_precooked": 0.3}, ing) > \
        like({"maize_flour": 0.7, "beans_dry": 0.3}, ing)                       # processed > raw
    assert like({"maize_flour": 0.62, "bean_flour_precooked": 0.3, "sugar": 0.08}, ing) > \
        like({"maize_flour": 0.7, "bean_flour_precooked": 0.3}, ing)            # some sugar helps
    assert like({"maize_flour": 0.62, "bean_flour_precooked": 0.3, "sugar": 0.08}, ing) > \
        like({"maize_flour": 0.5, "bean_flour_precooked": 0.3, "sugar": 0.20}, ing)  # too sweet
    assert like({"maize_flour": 0.8, "bean_flour_precooked": 0.2}, ing) > \
        like({"maize_flour": 0.4, "bean_flour_precooked": 0.6}, ing)            # beany


def test_propose_next_returns_valid_results(ing):
    t = load_template("school_uji")
    props = bo.propose_next(pd.DataFrame(), ing, t, n=3, seed=0)
    assert len(props) == 3
    for p in props:
        assert p["status"] == "optimal" and "predicted_score" in p and "uncertainty" in p


def _run_loop(ing, t, pool, seed, rounds, use_bo):
    rng = np.random.default_rng(seed)
    rows, last = [], []
    order = rng.permutation(len(pool))
    for rnd in range(rounds):
        if use_bo:
            last = bo.propose_next(pd.DataFrame(rows), ing, t, n=3, seed=seed * 100 + rnd,
                                   candidates=pool)
            picks = [bo.result_shares(p) for p in last]
        else:
            picks = [pool[k] for k in order[rnd * 3:rnd * 3 + 3]]
        for j, shares in enumerate(picks):
            score = bo.simulate_panel(shares, ing, np.random.default_rng([seed, rnd, j]))
            rows.append(bo.shares_to_row(shares, rnd, score))
    return max(r["score"] for r in rows), last


def test_bo_beats_random(ing):
    t = load_template("school_uji")
    bo_best, rand_best = [], []
    for seed in range(5):
        pool = bo.feasible_candidates(ing, t, seed=seed)
        b, last = _run_loop(ing, t, pool, seed, rounds=8, use_bo=True)
        r, _ = _run_loop(ing, t, pool, seed, rounds=8, use_bo=False)
        assert all(p["uncertainty"] is not None for p in last), "propose_next is not using a model"
        bo_best.append(b)
        rand_best.append(r)
    assert np.mean(bo_best) > np.mean(rand_best)


def test_propose_next_reads_mock_panel_csv(ing):
    """P4 format: one row per taster; propose_next averages per recipe and fits the GP."""
    from mseto.data_loader import DATA_DIR
    panel = pd.read_csv(DATA_DIR / "mock_panel.csv")
    assert {"score", "round", "taster_id"} <= set(panel.columns)
    assert panel["score"].between(1, 9).all()
    props = bo.propose_next(panel, ing, load_template("school_uji"), n=3)
    assert len(props) == 3 and all(p["uncertainty"] is not None for p in props)
