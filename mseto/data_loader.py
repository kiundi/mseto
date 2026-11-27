from pathlib import Path

import pandas as pd
import yaml

from .schema import REQUIRED_COLUMNS

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
TEMPLATE_DIR = ROOT / "templates"


def load_ingredients(path: str | Path | None = None) -> pd.DataFrame:
    """Load the ingredient table. Uses data/ingredients.csv if present, else the placeholder sample."""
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
    return df.set_index("id", drop=False)


def list_templates() -> list[str]:
    return sorted(p.stem for p in TEMPLATE_DIR.glob("*.yaml"))


def load_template(template_id: str) -> dict:
    with open(TEMPLATE_DIR / f"{template_id}.yaml") as f:
        return yaml.safe_load(f)
