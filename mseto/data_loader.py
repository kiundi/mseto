from pathlib import Path

import pandas as pd
import yaml

from .schema import REQUIRED_COLUMNS

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
TEMPLATE_DIR = ROOT / "templates"


def load_ingredients(path: str | Path | None = None, county: str | None = None) -> pd.DataFrame:
    """Load the ingredient table. Uses data/ingredients.csv if present, else the placeholder sample.

    county: optional; replaces price_kes_per_kg with that county's prices from data/prices.csv
    (task D5). Ingredients without a price row for the county keep their default price."""
    if path is None:
        real = DATA_DIR / "ingredients.csv"
        path = real if real.exists() else DATA_DIR / "ingredients_sample.csv"
    df = pd.read_csv(path)
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{path} is missing required columns: {missing}")
    num = df.columns.drop(["id", "name", "group", "process_variant", "requires_soaking", "source", "notes",
                          "aa_imputed"], errors="ignore")
    df[num] = df[num].astype(float)
    df["requires_soaking"] = df["requires_soaking"].astype(str).str.lower().eq("true")
    df.attrs["path"] = str(path)
    df.attrs["is_placeholder"] = bool((df["source"] == "PLACEHOLDER").any())
    df = df.set_index("id", drop=False)
    if county:
        p = load_prices(county)
        hit = df.index.intersection(p.index)
        df.loc[hit, "price_kes_per_kg"] = p.loc[hit, "price_kes_per_kg"].astype(float)
        df.attrs["county"] = county
    return df


def load_prices(county: str | None = None) -> pd.DataFrame:
    """Dated ingredient prices (data/prices.csv). With `county`, one row per ingredient id."""
    path = DATA_DIR / "prices.csv"
    if not path.exists():
        return pd.DataFrame(columns=["id", "county", "price_kes_per_kg"]).set_index("id")
    p = pd.read_csv(path)
    if county is None:
        return p
    p = p[p["county"] == county]
    if p.empty:
        raise ValueError(f"No prices for county {county!r}; available: {list_counties()}")
    return p.set_index("id")


def list_counties() -> list[str]:
    path = DATA_DIR / "prices.csv"
    return sorted(pd.read_csv(path)["county"].unique()) if path.exists() else []


def list_templates() -> list[str]:
    return sorted(p.stem for p in TEMPLATE_DIR.glob("*.yaml"))


def load_template(template_id: str) -> dict:
    with open(TEMPLATE_DIR / f"{template_id}.yaml") as f:
        return yaml.safe_load(f)
