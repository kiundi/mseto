"""Write data/mock_panel.csv: MOCK taste-panel scores (task P4) in the real panel format.

Two rounds x 3 optimizer-approved school_uji recipes x 10 tasters, scored one taster at a time
with the synthetic preference model in mseto.bo (taste_liking + taster offset + noise).
Not real data. Run:  python scripts/make_mock_panel.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mseto import bo  # noqa: E402
from mseto.data_loader import DATA_DIR, load_ingredients, load_template  # noqa: E402

ing = load_ingredients(county="Nairobi")
pool = bo.feasible_candidates(ing, load_template("school_uji"), seed=7)
rng = np.random.default_rng(2026)
offsets = rng.normal(0, 0.6, 10)
rows = []
for rnd in range(2):
    for k in rng.choice(len(pool), 3, replace=False):
        shares = {i: round(s, 4) for i, s in pool[k].items()}
        for t in range(10):
            score = int(np.clip(np.rint(bo.taste_liking(shares, ing) + offsets[t] + rng.normal(0, 0.5)), 1, 9))
            rows.append({**shares, "score": score, "round": rnd, "taster_id": f"T{t + 1:02d}"})
df = pd.DataFrame(rows).fillna(0.0)
cols = sorted(c for c in df.columns if c not in ("score", "round", "taster_id")) + ["score", "round", "taster_id"]
df[cols].to_csv(DATA_DIR / "mock_panel.csv", index=False)
print(f"wrote {DATA_DIR / 'mock_panel.csv'} ({len(df)} rows, MOCK data)")
