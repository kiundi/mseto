"""Build data/ingredients.csv and data/prices.csv from real sources. Owner: data workstream.

    python scripts/build_ingredients.py            # uses cached downloads in data/raw/ when present
    python scripts/build_ingredients.py --refresh  # re-download FDC, KAMIS and WFP data

Pipeline (one function per step, so each can be tested on its own):
  1. read_kfct()          -> data/sources/kfct2018_extract.csv: proximates, water, Fe, Zn, phytate
                             transcribed from the Kenya Food Composition Tables 2018 PDF (FAO/GoK;
                             page numbers in the file). The PDF itself is not committed.
  2. fill_amino_acids()   -> USDA FoodData Central (SR Legacy) amino acids, converted to mg per g
                             protein using each FDC record's own protein value. KFCT's amino acid
                             table is incomplete for our foods (e.g. maize Met/Cys/Trp are "tr").
                             Set FDC_API_KEY or the public DEMO_KEY is used.
  3. add_phytate()        -> KFCT Table 2c; finger millet from FAO/INFOODS PhyFoodComp 1.0.
  4. add_quality_factors()-> digestibility (data/sources/digestibility.csv) and tannin
                             (data/sources/tannin.csv), each with a source and confidence.
  5. add_prices()         -> KAMIS (kamis.kilimo.go.ke) and WFP/HDX market prices -> data/prices.csv
                             for Nairobi, Kisumu and Uasin-Gishu; ingredient price = commodity price
                             + processing cost (data/sources/processing.csv).
  6. add_process_variants() is folded into the map: each processed form is its own row in
                             data/sources/ingredient_map.csv with a process_key.
  7. mseto.impute.impute_amino_acids() (task D6) predicts amino acids still missing (finger millet
                             is not in FDC), adds the `aa_imputed` flag and writes the uncertainty
                             table to data/aa_uncertainty.csv. It runs BEFORE writing, so the final
                             CSV has no missing numbers.
  8. write data/ingredients.csv and check it: pytest tests/test_data_contract.py

Raw downloads go to data/raw/ (git-ignored). Sources and caveats: data/SOURCES.md.
"""
import argparse
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mseto.impute import impute_amino_acids  # noqa: E402
from mseto.schema import AMINO_ACIDS, REQUIRED_COLUMNS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA, SRC, RAW = ROOT / "data", ROOT / "data" / "sources", ROOT / "data" / "raw"
USER_AGENT = "mseto-data-builder/0.1"

COUNTIES = ["Nairobi", "Kisumu", "Uasin-Gishu"]
DEFAULT_COUNTY = "Nairobi"
PRICE_WINDOW_DAYS = 90
OIL_DENSITY_KG_PER_L = 0.92

# FAO/INFOODS PhyFoodComp 1.0, cereals sheet, finger millet (Eleusine coracana) entries, rescaled
# to the KFCT finger millet flour moisture (11.3 g/100 g):
#   1050076 India, finger millet flour, 536.4 mg @ 12.06 g water (ref ph287)
#   1050213 India, ragi raw (IFCT 2017), 306 mg @ 10.89 g water
FINGER_MILLET_PHYTATE_MG = round((536.434 * 88.7 / 87.94 + 306 * 88.7 / 89.11) / 2, 1)

# Premix designed from KS 2839-3:2023 Annex A (fortified blended flour): Zn 40-80 mg/kg,
# total Fe >= 20 mg/kg. At 0.25% inclusion it supplies the minimum; at the templates' 0.5% cap
# it reaches the zinc maximum (80 mg/kg).
PREMIX_ZN_MG_PER_100G = 40 / 0.0025 / 10     # 1600 mg/100 g premix
PREMIX_FE_MG_PER_100G = 20 / 0.0025 / 10     # 800 mg/100 g premix
PREMIX_PRICE_KES_PER_KG = 4000               # ASSUMPTION - replace with a supplier quote

# Commodity -> (source, id or name). KAMIS product ids from kamis.kilimo.go.ke/site/market.
COMMODITIES = {
    "maize_flour": ("kamis", 249, "Maize Flour"),
    "white_sorghum": ("kamis", 56, "White Sorghum"),
    "finger_millet": ("kamis", 54, "Finger Millet"),
    "beans_rosecoco": ("kamis", 64, "Beans Rosecoco"),
    "cowpeas": ("kamis", 189, "Cowpeas"),
    "green_grams": ("kamis", 10, "Green Grams"),
    "pigeon_peas": ("kamis", 188, "Pigeon peas"),
    "groundnuts": ("kamis", 12, "Ground Nuts"),
    "sunflower_oil": ("kamis", 240, "Sunflower Oil"),
    "sugar": ("wfp", "Sugar", "Sugar"),
    "soybeans": ("fixed", 115, "Mkulima Online soya bean listing, KES 110-115/kg, accessed "
                               "2026-11-27 (asking price; LOW CONFIDENCE - no KAMIS/WFP series)"),
    "premix": ("fixed", PREMIX_PRICE_KES_PER_KG, "ASSUMPTION: Fe/Zn premix supplier price"),
    "skim_milk_powder": ("fixed", 900, "Bulk 25 kg skimmed milk powder listings, KES 888-1,060/kg "
                                       "(Jiji/Mybigorder, accessed 2026-11-27; asking prices, "
                                       "LOW CONFIDENCE)"),
}
WFP_FALLBACK = {"sunflower_oil": "Oil (vegetable, fortified)", "maize_flour": "Maize flour (white)"}
WFP_COUNTY_ALIASES = {"Uasin-Gishu": "Uasin Gishu"}


def _get(url, dest, refresh=False):
    dest = Path(dest)
    if dest.exists() and not refresh:
        return dest.read_bytes()
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as r:
        body = r.read()
    dest.write_bytes(body)
    return body


# ---------------------------------------------------------------------------------------------
def read_kfct():
    k = pd.read_csv(SRC / "kfct2018_extract.csv", dtype={"kfct_code": str, "phytate_code": str})
    return k.set_index("kfct_code")


def fetch_fdc(fdc_id, refresh=False):
    """FDC food record. The public DEMO_KEY is rate-limited (HTTP 429); on failure we fall back
    to any cached FDC search response in data/raw/fdc/ that contains the same record."""
    key = os.environ.get("FDC_API_KEY", "DEMO_KEY")
    url = f"https://api.nal.usda.gov/fdc/v1/food/{fdc_id}?api_key={key}&format=full"
    try:
        return json.loads(_get(url, RAW / "fdc" / f"{fdc_id}.json", refresh))
    except urllib.error.HTTPError:
        for f in sorted((RAW / "fdc").glob("*.json")):
            data = json.loads(f.read_text())
            for food in data.get("foods", []) if isinstance(data, dict) else []:
                if food.get("fdcId") == fdc_id:
                    (RAW / "fdc" / f"{fdc_id}.json").write_text(json.dumps(food))
                    return food
        raise


FDC_NUMBERS = {"203": "protein", "501": "trp", "502": "thr", "503": "ile", "504": "leu",
               "505": "lys", "506": "met", "507": "cys", "508": "phe", "509": "tyr",
               "510": "val", "512": "his"}


def fdc_amino_acids(fdc_id, refresh=False):
    """mg amino acid per g protein, from one FDC record (SAA = Met+Cys, AAA = Phe+Tyr)."""
    food = fetch_fdc(fdc_id, refresh)
    v = {}
    for n in food.get("foodNutrients", []):
        num = str(n.get("nutrient", {}).get("number", n.get("nutrientNumber", "")))
        amount = n.get("amount", n.get("value"))
        if num in FDC_NUMBERS and amount is not None:
            v[FDC_NUMBERS[num]] = float(amount)
    p = v["protein"]
    per_g = {a: v[a] * 1000 / p for a in ["his", "ile", "leu", "lys", "thr", "trp", "val"]}
    per_g["saa"] = (v["met"] + v["cys"]) * 1000 / p
    per_g["aaa"] = (v["phe"] + v["tyr"]) * 1000 / p
    return {a: round(per_g[a], 1) for a in AMINO_ACIDS}, food.get("description", "")


# ---------------------------------------------------------------------------------------------
def kfct_amino_acids(code):
    """mg per g protein from KFCT Table 3b (mg per g nitrogen), divided by the food's N factor."""
    t = pd.read_csv(SRC / "kfct2018_amino_acids.csv", dtype={"kfct_code": str}).set_index("kfct_code")
    r = t.loc[code]
    f = float(r["n_factor"])
    per_g = {a: float(r[a]) / f for a in ["his", "ile", "leu", "lys", "thr", "trp", "val"]}
    per_g["saa"] = (float(r["met"]) + float(r["cys"])) / f
    per_g["aaa"] = (float(r["phe"]) + float(r["tyr"])) / f
    return {a: round(per_g[a], 1) for a in AMINO_ACIDS}


AA_FROM_KFCT = {"06017": "06022"}   # skimmed milk powder uses the KFCT cow's milk profile


def fetch_kamis(product_id, refresh=False):
    url = f"https://kamis.kilimo.go.ke/site/market?product={product_id}&per_page=3000"
    page = _get(url, RAW / "kamis" / f"p{product_id}.html", refresh).decode("utf-8", "replace")
    rows = []
    for tr in re.findall(r"<tr>(.*?)</tr>", page, re.S)[1:]:
        c = [html.unescape(re.sub("<[^>]+>", "", x)).strip()
             for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
        if len(c) < 10:
            continue
        rows.append({"commodity": c[0], "market": c[4], "wholesale": _num(c[5]), "retail": _num(c[6]),
                     "unit": re.sub(r"[\d.,\s]", "", c[6] if c[6] != "-" else c[5]).lower(),
                     "county": c[8], "date": c[9]})
    return pd.DataFrame(rows)


def _num(s):
    m = re.match(r"([\d.,]+)", s or "")
    return float(m.group(1).replace(",", "")) if m else None


def fetch_wfp(refresh=False):
    url = ("https://data.humdata.org/dataset/e0d3fba6-f9a2-45d7-b949-140c455197ff/resource/"
           "517ee1bf-2437-4f8c-aa1b-cb9925b9d437/download/wfp_food_prices_ken.csv")
    _get(url, RAW / "wfp_food_prices_ken.csv", refresh)
    return pd.read_csv(RAW / "wfp_food_prices_ken.csv", skiprows=[1] if _has_hxl() else None)


def _has_hxl():
    with open(RAW / "wfp_food_prices_ken.csv") as f:
        f.readline()
        return f.readline().startswith("#")


def _window(df, end):
    start = (pd.Timestamp(end) - timedelta(days=PRICE_WINDOW_DAYS)).strftime("%Y-%m-%d")
    return df[(df["date"] >= start) & (df["date"] <= end)]


def commodity_prices(refresh=False):
    """One row per (commodity, county): median KES/kg over the last PRICE_WINDOW_DAYS."""
    wfp = fetch_wfp(refresh)
    out = []
    for key, (src, ref, label) in COMMODITIES.items():
        for county in COUNTIES:
            row = {"commodity": key, "county": county}
            if src == "fixed":
                row.update(price=float(ref), basis="fixed", market="-", n_obs=0,
                           date=date.today().isoformat(), source=label)
            elif src == "kamis":
                df = fetch_kamis(ref, refresh)
                df = df[(df["county"] != "test")]
                row.update(_kamis_price(df, county, key, label))
                if row.get("price") is None and key in WFP_FALLBACK:
                    row.update(_wfp_price(wfp, WFP_FALLBACK[key], county, key))
            else:
                row.update(_wfp_price(wfp, ref, county, key))
            out.append(row)
    return pd.DataFrame(out)


def _per_kg(price, unit, key):
    if price is None:
        return None
    if "lt" in unit or key == "sunflower_oil":
        return price / OIL_DENSITY_KG_PER_L
    return price


def _kamis_price(df, county, key, label):
    end = df["date"].max()
    for scope, sub in ((county, df[df["county"] == county]), ("national", df)):
        w = _window(sub, end)
        for col in ("wholesale", "retail"):
            v = w[col].dropna()
            if len(v) >= 3:
                unit = w["unit"].mode().iat[0] if len(w) else "kg"
                return {"price": round(_per_kg(float(v.median()), unit, key), 1), "basis": col,
                        "market": f"median of {w['market'].nunique()} {scope} markets",
                        "n_obs": int(len(v)), "date": w["date"].max(),
                        "source": f"KAMIS {label} ({col}, {scope}"
                                  f"{'' if scope == county else ' fallback'}, "
                                  f"{PRICE_WINDOW_DAYS} days to {w['date'].max()})"}
    return {"price": None}


def _wfp_price(wfp, commodity, county, key):
    df = wfp[(wfp["commodity"] == commodity) & (wfp["pricetype"] == "Retail")].copy()
    df["date"] = df["date"].astype(str)
    end = df["date"].max()
    name = WFP_COUNTY_ALIASES.get(county, county)
    for scope, sub in ((county, df[df["admin1"].str.contains(name, case=False, na=False)
                                   | df["admin2"].str.contains(name, case=False, na=False)]),
                       ("national", df)):
        w = _window(sub, end)
        v = pd.to_numeric(w["price"], errors="coerce").dropna()
        if len(v) >= 3:
            unit = str(w["unit"].mode().iat[0])
            price = float(v.median()) / (OIL_DENSITY_KG_PER_L if unit == "L" else 1)
            return {"price": round(price, 1), "basis": "retail",
                    "market": f"median of {w['market'].nunique()} {scope} markets",
                    "n_obs": int(len(v)), "date": w["date"].max(),
                    "source": f"WFP/HDX {commodity} (retail, {scope}"
                              f"{'' if scope == county else ' fallback'}, "
                              f"{PRICE_WINDOW_DAYS} days to {w['date'].max()})"}
    return {"price": None}


# ---------------------------------------------------------------------------------------------
def build(refresh=False):
    m = pd.read_csv(SRC / "ingredient_map.csv", dtype={"kfct_code": str, "fdc_id": "Int64"})
    kfct = read_kfct()
    dig = pd.read_csv(SRC / "digestibility.csv").set_index("key")
    tan = pd.read_csv(SRC / "tannin.csv").set_index("key")
    proc = pd.read_csv(SRC / "processing.csv").set_index("key")
    prices = commodity_prices(refresh)

    rows, price_rows = [], []
    for _, r in m.iterrows():
        row = {c: r[c] for c in ["id", "name", "group", "process_variant",
                                 "prep_minutes", "requires_soaking"]}
        src = []
        if r["id"] == "micronutrient_premix":
            row.update(water_g=0, energy_kcal=0, protein_g=0, fat_g=0, fibre_g=0,
                       iron_mg=PREMIX_FE_MG_PER_100G, zinc_mg=PREMIX_ZN_MG_PER_100G, phytate_mg=0)
            src.append("KS2839-3:2023 Annex A (designed premix)")
        else:
            k = kfct.loc[r["kfct_code"]]
            row.update({c: float(k[c]) for c in ["water_g", "energy_kcal", "protein_g", "fat_g",
                                                 "fibre_g", "iron_mg", "zinc_mg"]})
            src.append(f"KFCT2018:{r['kfct_code']}")
            if r["id"] == "millet_flour":
                row["phytate_mg"] = FINGER_MILLET_PHYTATE_MG
                src.append("PhyFoodComp1.0:1050076+1050213")
            elif pd.isna(k["phytate_mg"]):
                row["phytate_mg"] = 0.0
            else:
                phy = float(k["phytate_mg"])
                if pd.notna(k["phytate_source_water_g"]):     # rescale to this food's dry matter
                    phy *= (100 - k["water_g"]) / (100 - k["phytate_source_water_g"])
                row["phytate_mg"] = round(phy, 1)
        row["phytate_mg"] = round(row["phytate_mg"] * float(proc.loc[r["process_key"], "phytate_factor"]), 1)
        if proc.loc[r["process_key"], "phytate_factor"] != 1:
            src.append("phytate: Gibson&Hotz2001")

        if pd.notna(r["fdc_id"]):
            aa, _ = fdc_amino_acids(int(r["fdc_id"]), refresh)
            src.append(f"FDC:{int(r['fdc_id'])}")
        elif r["kfct_code"] in AA_FROM_KFCT:
            aa = kfct_amino_acids(AA_FROM_KFCT[r["kfct_code"]])
            src.append(f"KFCT2018 Table 3b:{AA_FROM_KFCT[r['kfct_code']]}")
        elif row["protein_g"] > 5:
            aa = {a: float("nan") for a in AMINO_ACIDS}       # imputed below (D6)
        else:
            aa = {a: 0.0 for a in AMINO_ACIDS}
        row.update(aa)
        row["ileal_digestibility"] = float(dig.loc[r["digestibility_key"], "value"])
        row["tannin_pct"] = float(tan.loc[r["tannin_key"], "tannin_pct"])

        cost = float(proc.loc[r["process_key"], "cost_kes_per_kg"])
        for county in COUNTIES:
            c = prices[(prices["commodity"] == r["price_commodity"]) & (prices["county"] == county)].iloc[0]
            if c["price"] is None or pd.isna(c["price"]):
                raise RuntimeError(f"No price for {r['price_commodity']} in {county}")
            price_rows.append({
                "id": r["id"], "county": county, "market": c["market"],
                "price_kes_per_kg": round(float(c["price"]) + cost, 1), "date": c["date"],
                "source": c["source"], "commodity": r["price_commodity"],
                "commodity_price_kes_per_kg": c["price"], "price_basis": c["basis"],
                "processing_cost_kes_per_kg": cost, "n_obs": c["n_obs"]})
        row["price_kes_per_kg"] = next(p["price_kes_per_kg"] for p in price_rows
                                       if p["id"] == r["id"] and p["county"] == DEFAULT_COUNTY)
        row["source"] = "; ".join(src)
        row["notes"] = proc.loc[r["process_key"], "description"] if r["process_key"] != "none" else ""
        rows.append(row)

    ing = pd.DataFrame(rows).set_index("id", drop=False)
    ing, unc = impute_amino_acids(ing)
    for a in AMINO_ACIDS:
        ing[a] = ing[a].round(1)
    cols = REQUIRED_COLUMNS + ["water_g", "aa_imputed", "notes"]
    ing[cols].to_csv(DATA / "ingredients.csv", index=False)
    unc[unc.notna().any(axis=1)].round(2).to_csv(DATA / "aa_uncertainty.csv", index_label="id")
    pd.DataFrame(price_rows).to_csv(DATA / "prices.csv", index=False)
    print(f"wrote {DATA / 'ingredients.csv'} ({len(ing)} rows), prices.csv, aa_uncertainty.csv")
    return ing


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--refresh", action="store_true", help="re-download all online sources")
    build(ap.parse_args().refresh)


if __name__ == "__main__":
    main()
