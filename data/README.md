# Data dictionary — `ingredients*.csv`

This file is the **contract between the data workstream and everyone else**. The solver, UI and tests all read this format, so do not rename columns without agreeing with the team. You can add new columns; `tests/test_data_contract.py` only checks the required ones.

`ingredients.csv` holds **real, sourced values** built by `scripts/build_ingredients.py`; every source and caveat is in [SOURCES.md](SOURCES.md). `ingredients_sample.csv` keeps the original placeholder numbers (some tests pin to it). `mseto.data_loader.load_ingredients()` uses `ingredients.csv` when it exists and falls back to the sample otherwise; `load_ingredients(county="Kisumu")` swaps in that county's prices from `prices.csv`.

| Column | Unit | Meaning |
|---|---|---|
| `id` | – | Unique snake_case key, e.g. `bean_flour_precooked` |
| `name` | – | Human-readable name |
| `group` | – | `cereal`, `legume`, `other`, `premix` |
| `process_variant` | – | `raw`, `fermented`, `precooked`, `roasted`, `toasted`, `germinated`, `extruded`. Each processed form is its own row |
| `energy_kcal`, `protein_g`, `fat_g`, `fibre_g` | per 100 g | Proximates |
| `iron_mg`, `zinc_mg`, `phytate_mg` | per 100 g | Minerals and phytate |
| `tannin_pct` | % | Tannin content (KS limit for blends is 0.3%) |
| `his, ile, leu, lys, saa, aaa, thr, trp, val` | **mg per g protein** | The nine indispensable amino acids. `saa` = Met+Cys and `aaa` = Phe+Tyr |
| `ileal_digestibility` | 0–1 | Single true-ileal protein digestibility coefficient. This is a simplification: real DIAAS uses one coefficient per amino acid. Label all scores "estimated" |
| `price_kes_per_kg` | KES/kg | **Delivered and processed** price, including processing energy |
| `prep_minutes` | min | Household cooking time once in the product |
| `requires_soaking` | bool | True if the household must soak it first |
| `source` | – | Where the numbers came from: `KFCT2018:<code>`, `FDC:<fdcId>`, `PhyFoodComp`, or `PLACEHOLDER` |
| `notes` | – | Free text |
| `water_g` | g per 100 g | *Optional.* Moisture; needed for templates with `dry_matter_basis` |
| `aa_imputed` | bool | *Optional.* True if any amino acid in this row was predicted by `mseto.impute` (task D6) rather than measured |

## `prices.csv`
One row per ingredient and county: `id, county, market, price_kes_per_kg, date, source`, plus `commodity`, `commodity_price_kes_per_kg`, `price_basis` (wholesale/retail/fixed), `processing_cost_kes_per_kg` and `n_obs`. `price_kes_per_kg` = commodity price + processing cost.

## Sources (details in SOURCES.md)
- Kenya Food Composition Tables 2018: proximates, minerals, phytate, some amino acids. No explicit licence, so credit the source.
- USDA FoodData Central API: fills amino acid gaps (CC0, free API key).
- FAO/INFOODS PhyFoodComp and uPulses: phytate, processed pulses.
- Prices: KAMIS (kamis.kilimo.go.ke, scraped by the build script) and WFP/HDX (now updated to Oct 2026). Record the date.
