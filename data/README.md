# Data dictionary — `ingredients*.csv`

This file is the **contract between the data workstream and everyone else**. The solver, UI and tests all read this format, so do not rename columns without agreeing with the team. You can add new columns; `tests/test_data_contract.py` only checks the required ones.

`ingredients_sample.csv` holds **placeholder numbers** so the rest of the team can build before real data lands. The data workstream's job is to produce `ingredients.csv` with real, sourced values. `mseto.data_loader.load_ingredients()` uses `ingredients.csv` when it exists and falls back to the sample otherwise.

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
| `aa_imputed` | bool | *Optional.* True if any amino acid in this row was predicted by `mseto.impute` (task D6) rather than measured |

## Sources (see the research report for caveats)
- Kenya Food Composition Tables 2018: proximates, minerals, phytate, some amino acids. No explicit licence, so credit the source.
- USDA FoodData Central API: fills amino acid gaps (CC0, free API key).
- FAO/INFOODS PhyFoodComp and uPulses: phytate, processed pulses.
- Prices: WFP/HDX (data ends Aug 2024), IFPRI monthly reports, KAMIS (no API), or your own market survey. Record the date.
