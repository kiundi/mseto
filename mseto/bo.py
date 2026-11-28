"""Taste-learning loop: Bayesian optimization over optimizer-approved blends.
Owner: optimization workstream (task O7, MVP).

The LP guarantees nutrition and price, but it can't know which blend people will like. This
module searches for the best-tasting blend using only a few rounds of taste panels, and it
only ever proposes blends that the LP has already approved:

    feasible_candidates()  ->  a pool of blends that each satisfy every LP constraint
    simulate_panel()       ->  a SYNTHETIC taste panel for demos and tests (not real data!)
    propose_next()         ->  the next n blends to taste, ranked by a learned model

History format (a pandas DataFrame, one row per tasted recipe):
    <ingredient id columns with shares 0-1>, "score" (mean 9-point hedonic), "round" (int)
    An optional "taster_id" column (one row per taster, as in data/mock_panel.csv) is allowed:
    rows are averaged per recipe and round before fitting.
"""
import numpy as np
import pandas as pd

from .solver import build_result, eligible_ingredients, solve_shares

HISTORY_META_COLS = ["score", "round", "taster_id"]
PROCESSED_VARIANTS = {"roasted", "precooked", "toasted"}
_MIN_SHARE = 1e-6


# ---------------------------------------------------------------------------------------------
# 1. Candidate pool
# ---------------------------------------------------------------------------------------------
def feasible_candidates(ing, template, n=200, seed=0, track3_overrides=None, n_lp=30,
                        price_sigma=1.0):
    """Return up to `n` distinct share dicts {ingredient_id: share}, each satisfying every LP
    constraint the solver enforces.

    How: (1) re-solve the LP `n_lp` times with randomly perturbed prices in the OBJECTIVE only
    (the cost cap still uses the real prices), which lands on different corners of the feasible
    region (a wide `price_sigma` also reaches corners using pricier items such as sugar); (2) fill the rest with random convex combinations of those corners. All constraints
    are linear, so any convex combination of feasible blends is itself feasible.

    Convex combinations are skipped if they use more than template["max_ingredients"] items,
    so the pool keeps working once task O4 makes that a hard constraint.
    """
    rng = np.random.default_rng(seed)
    pool = eligible_ingredients(ing, template, track3_overrides)
    prices = pool["price_kes_per_kg"].astype(float)

    vertices, seen = [], set()

    def _add(shares, target):
        key = _key(shares)
        if key not in seen:
            seen.add(key)
            target.append(shares)

    base, _ = solve_shares(ing, template, track3_overrides)
    base = {i: float(s) for i, s in base.items()} if base is not None else None
    if base is None:
        return []
    _add(base, vertices)
    for _ in range(n_lp - 1):
        noisy = (prices * rng.lognormal(0.0, price_sigma, len(prices))).to_dict()
        shares, _ = solve_shares(ing, template, track3_overrides, objective_prices=noisy)
        if shares is not None:
            _add({i: float(s) for i, s in shares.items()}, vertices)

    candidates = list(vertices)
    max_items = template.get("max_ingredients")
    attempts = 0
    while len(candidates) < n and len(vertices) > 1 and attempts < 20 * n:
        attempts += 1
        k = int(rng.integers(2, min(3, len(vertices)) + 1))
        picks = rng.choice(len(vertices), size=k, replace=False)
        weights = rng.dirichlet(np.ones(k))
        mix = {}
        for w, p in zip(weights, picks):
            for i, s in vertices[p].items():
                mix[i] = mix.get(i, 0.0) + w * s
        mix = {i: float(s) for i, s in mix.items() if s > _MIN_SHARE}
        if max_items and len(mix) > max_items:
            continue
        _add(mix, candidates)
    return candidates[:n]


def _key(shares, ndigits=4):
    return tuple(sorted((i, round(s, ndigits)) for i, s in shares.items() if round(s, ndigits) > 0))


# ---------------------------------------------------------------------------------------------
# 2. Synthetic taste panel (for demos and tests only)
# ---------------------------------------------------------------------------------------------
def taste_liking(shares, ing):
    """Noise-free liking (roughly 1-9) of the SYNTHETIC taster model. Used by simulate_panel and
    useful for checking that the model behaves sensibly (task P4)."""
    group = ing["group"].reindex(list(shares)).fillna("other")
    variant = ing["process_variant"].reindex(list(shares)).fillna("raw")

    sugar = sum(s for i, s in shares.items() if i == "sugar")
    legume = sum(s for i, s in shares.items() if group[i] == "legume")
    processed = sum(s for i, s in shares.items()
                    if group[i] == "legume" and variant[i] in PROCESSED_VARIANTS)
    raw_legume = legume - processed

    liking = 6.0
    liking += 1.5 * sugar / 0.08 if sugar <= 0.08 else 1.5 - 20.0 * (sugar - 0.08)
    liking += 2.0 * min(processed, 0.30)            # nutty, toasted notes
    liking -= 5.0 * raw_legume                      # raw-bean taste
    liking -= 8.0 * max(0.0, legume - 0.25)         # beany flavour at high legume share
    return liking


_PANEL_SEED = 2026   # the same simulated people taste every round, like a real panel


def simulate_panel(shares, ing, rng, n_tasters=10):
    """SYNTHETIC taste panel: returns the mean 9-point hedonic score of `n_tasters` simulated
    adults. This is a made-up preference model so the loop can be demoed and tested before any
    real panel runs. Never present its scores as data. Real scores come from P4's protocol.

    The simulated taster (see taste_liking):
      - likes sugar up to about 8% of the blend, then likes it less
      - prefers roasted / precooked / toasted legumes and dislikes raw legumes
      - dislikes a high total legume share (beany flavour) above about 25%
    Each simulated person has a fixed personal offset (some score everything higher), and each
    tasting adds Gaussian noise. Scores are rounded to whole points and clipped to 1-9.

    `rng` is a numpy Generator or an int seed. The same seed always gives the same score.
    """
    rng = np.random.default_rng(rng)
    taster_offset = np.random.default_rng(_PANEL_SEED).normal(0.0, 0.6, n_tasters)
    noise = rng.normal(0.0, 0.5, n_tasters)
    scores = np.clip(np.rint(taste_liking(shares, ing) + taster_offset + noise), 1, 9)
    return round(float(scores.mean()), 2)


# ---------------------------------------------------------------------------------------------
# 3. Proposing the next recipes
# ---------------------------------------------------------------------------------------------
def history_to_xy(history_df, ids):
    """Average per-taster rows into one row per recipe+round. Returns (X shares matrix, y scores)."""
    if history_df is None or history_df.empty:
        return np.empty((0, len(ids))), np.empty(0)
    share_cols = [c for c in history_df.columns if c not in HISTORY_META_COLS]
    df = history_df.copy()
    df[share_cols] = df[share_cols].fillna(0.0)
    df = df.groupby(share_cols + ["round"], as_index=False)["score"].mean()
    X = df.reindex(columns=ids, fill_value=0.0).to_numpy(float)
    return X, df["score"].to_numpy(float)


def shares_to_row(shares, round_no, score=None):
    row = dict(shares)
    row["round"] = round_no
    if score is not None:
        row["score"] = score
    return row


MIN_POINTS_FOR_MODEL = 3
DIVERSITY_L1 = 0.1     # proposals in one round differ by at least this much in shares
EI_XI = 0.01


def blend_features(X, ids, ing):
    """Model features for share rows X (columns = ids).

    ~14 raw shares are too many dimensions for 10-25 tastings, so the GP sees what plausibly
    drives liking, derived from the ingredient table (not from the simulator):
      - share of each non-cereal, non-legume item (sugar, oil, premix, ...)
      - total cereal, total legume, and processed (roasted/precooked/toasted) legume share
    """
    X = np.asarray(X, float)
    group = ing["group"].reindex(ids).fillna("other").to_numpy()
    processed = ing["process_variant"].reindex(ids).isin(PROCESSED_VARIANTS).to_numpy()
    other = (group != "cereal") & (group != "legume")
    cols = [X[:, other],
            X[:, group == "cereal"].sum(axis=1, keepdims=True),
            X[:, group == "legume"].sum(axis=1, keepdims=True),
            X[:, (group == "legume") & processed].sum(axis=1, keepdims=True)]
    return np.hstack(cols)


def fit_taste_model(X, y, seed=0):
    """Gaussian process with one length scale per feature (ARD) and a noise term."""
    from sklearn.gaussian_process import GaussianProcessRegressor
    from sklearn.gaussian_process.kernels import ConstantKernel, Matern, WhiteKernel

    kernel = (ConstantKernel(1.0, (1e-2, 1e2))
              * Matern(length_scale=np.ones(X.shape[1]), length_scale_bounds=(0.05, 10), nu=2.5)
              + WhiteKernel(0.1, (1e-3, 1.0)))
    gp = GaussianProcessRegressor(kernel, normalize_y=True, n_restarts_optimizer=0,
                                  random_state=seed)
    return gp.fit(X, y)


def expected_improvement(mu, sigma, best, xi=EI_XI):
    from scipy.stats import norm

    sigma = np.maximum(sigma, 1e-9)
    z = (mu - best - xi) / sigma
    return (mu - best - xi) * norm.cdf(z) + sigma * norm.pdf(z)


def propose_next(history_df, ing, template, n=3, seed=0, candidates=None, track3_overrides=None):
    """Return the next `n` blends to taste: each is a RESULT_SCHEMA result dict (from
    solver.build_result) plus "predicted_score" and "uncertainty" (None when no model is used).

    With fewer than MIN_POINTS_FOR_MODEL scored recipes, picks at random among the candidates.
    After that it fits a Gaussian process (fit_taste_model) on blend_features and picks the
    untasted candidates with the highest expected improvement over the best score so far,
    keeping proposals in a round at least DIVERSITY_L1 apart.

    `candidates` can be passed in to reuse a cached pool from feasible_candidates().
    """
    import warnings

    rng = np.random.default_rng(seed)
    if candidates is None:
        candidates = feasible_candidates(ing, template, seed=seed, track3_overrides=track3_overrides)
    if not candidates:
        return []

    hist_ids = [c for c in getattr(history_df, "columns", []) if c not in HISTORY_META_COLS]
    ids = sorted({i for c in candidates for i in c} | {i for i in hist_ids if i in ing.index})
    X_hist, y_hist = history_to_xy(history_df, ids)
    tasted = {tuple(np.round(row, 4)) for row in X_hist}
    Xc = np.array([[c.get(i, 0.0) for i in ids] for c in candidates])
    untasted = [k for k in range(len(candidates)) if tuple(np.round(Xc[k], 4)) not in tasted]
    pool = untasted or list(range(len(candidates)))

    mu = sigma = None
    if len(y_hist) >= MIN_POINTS_FOR_MODEL:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")      # sklearn convergence chatter on tiny data
            gp = fit_taste_model(blend_features(X_hist, ids, ing), y_hist, seed)
            mu, sigma = gp.predict(blend_features(Xc[pool], ids, ing), return_std=True)
        order = np.argsort(-expected_improvement(mu, sigma, y_hist.max()))
        chosen = []
        for o in order:
            if all(np.abs(Xc[pool[o]] - Xc[pool[c]]).sum() >= DIVERSITY_L1 for c in chosen):
                chosen.append(o)
            if len(chosen) == n:
                break
        for o in order:                          # top up if the diversity rule was too strict
            if len(chosen) == n:
                break
            if o not in chosen:
                chosen.append(o)
    else:
        chosen = list(rng.choice(len(pool), size=min(n, len(pool)), replace=False))

    out = []
    for o in chosen:
        result = build_result(candidates[pool[o]], ing, template)
        result["predicted_score"] = None if mu is None else round(float(mu[o]), 2)
        result["uncertainty"] = None if sigma is None else round(float(sigma[o]), 2)
        out.append(result)
    return out


def result_shares(result):
    """{id: share} from a result dict's blend list."""
    return {b["id"]: b["share"] for b in result["blend"]}
