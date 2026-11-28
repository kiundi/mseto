# Mseto

**An AI blend designer for affordable Kenyan protein foods.** Small millers, food SMEs and school-meal suppliers describe the product they want (e.g. *"cheap uji for nursery kids, under 10 bob a cup, no soy"*). Mseto finds the cheapest blend of local cereals and legumes that meets nutrition and protein-quality targets, cooks like a familiar Kenyan food and fits a price per serving. It then learns which of those blends people like best in a few taste-panel rounds.

**Data:** real, cited values from the Kenya Food Composition Tables 2018, USDA FoodData Central, FAO/INFOODS PhyFoodComp and FAO/WHO, with KAMIS and WFP market prices to November 2026 ([data/SOURCES.md](data/SOURCES.md)). Some prices (soy, milk powder, premix, processing) are flagged low-confidence, and protein-quality scores are estimates: a real product needs lab testing.

## Results on November 2026 Nairobi prices
| Product | Cheapest blend that meets every target | Cost per serving |
|---|---|---|
| School uji (50 g) | Maize 79%, soy 21% · DIAAS 0.75 · phytate:Zn 13.7 | **KES 4.55** |
| Infant porridge, 6-23 months (40 g) | Maize 59%, soy 20%, sugar 10%, milk powder 8.5%, oil 2% · DIAAS 0.85 | **KES 7.08** |
| Demo brief: infant porridge, no soy, under KES 10 | Maize 67%, milk powder 18%, groundnut 10%, cowpea 5%, oil 1% | **KES 9.90** |

The infant blend is effectively corn-soy-milk, the formula of WFP/UNICEF Super Cereal Plus, found from local prices alone. Details: [docs/worked_example.md](docs/worked_example.md).

## Quickstart
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -q                               # all pass (about 75 tests, ~1-2 minutes)
streamlit run app/streamlit_app.py      # opens http://localhost:8501
```
Optional: `export ANTHROPIC_API_KEY=...` turns on Claude for brief parsing and the spec-sheet explanation. Without a key the app uses a deterministic rules parser, so the demo never depends on the network. To rebuild the data from the sources: `python scripts/build_ingredients.py --refresh`.

**Presenting?** Follow the 4-minute demo script at the end of [TASKS.md](TASKS.md).

## Where the AI is
Mseto uses each technique for the job it is good at. The optimizer gives guarantees; the learning components handle what can't be written down as a formula.

| Component | File | What it does | What it never does |
|---|---|---|---|
| **Optimizer** (linear program) | `mseto/solver.py` | *Guarantees* nutrition targets, Track 3 rules and price per serving | Guess. Every blend it returns is checked against every constraint |
| **Taste-learning loop** (Bayesian optimization, Gaussian process) | `mseto/bo.py` | Learns what people like from a few rounds of 3 tastings and proposes the next blends to try. It searches **only among optimizer-approved blends**, so taste never trades away nutrition or price | Propose a blend that fails a constraint |
| **ML imputation** (KNN / GP) | `mseto/impute.py` | Fills amino acid gaps in the food tables from similar foods, with an uncertainty per value and an `aa_imputed` flag | Overwrite a measured value |
| **LLM** | `mseto/brief.py`, `mseto/specsheet.py` | Turns a plain-language brief into a template patch, checked against a strict allowlist, and explains results in plain English or Kiswahili | Compute or invent nutrient numbers |

Each component has a working fallback (random proposals before 3 tastings, a regex brief parser, a template spec sheet), so the demo runs with no API key and no network. On the synthetic panel, the Gaussian-process loop reached a best score of 7.70/9 after 8 rounds versus 7.11 for random optimizer-approved picks (9 wins, 1 tie in 10 runs).

> The taste scores in the app come from a **synthetic** panel (`bo.simulate_panel`) until a real panel runs. They are for demonstrating the loop, not evidence of liking.

## How the pieces fit
```
"cheap uji, under 10 bob, no soy" ─► mseto/brief.py (LLM or rules → validated patch)
                                                 │
data/ingredients*.csv ──► mseto/data_loader.py ──┤      (built by scripts/build_ingredients.py,
templates/*.yaml ────────────────────────────────┤       gaps filled by mseto/impute.py)
                                                 ▼
                                    mseto/solver.py  (LP/MIP, PuLP)
                                    mseto/nutrition.py (DIAAS, phytate)
                                                 │  result dict (RESULT_SCHEMA)
                    ┌────────────────────────────┼────────────────────────────┐
                    ▼                            ▼                            ▼
          mseto/bo.py (taste loop:       app/streamlit_app.py        mseto/specsheet.py
          GP over feasible blends)       (designer + taste tabs)     (+ LLM explanation)
```

| Folder | Owner | Contents |
|---|---|---|
| `data/`, `mseto/impute.py` | Data | Ingredient table, data dictionary, amino acid imputation |
| `templates/` | Product | Product targets and Track 3 rules |
| `mseto/solver.py`, `nutrition.py`, `bo.py` | Optimization | The optimizer and the taste-learning loop |
| `app/`, `mseto/specsheet.py`, `brief.py` | App | UI, brief parsing, spec sheet |
| `tests/` | Everyone | Contract tests: your green light for merging |

See **[TASKS.md](TASKS.md)** for the task board and **[CONTRIBUTING.md](CONTRIBUTING.md)** for the git workflow.

## Do we need heavy compute?
No. Everything here runs on an ordinary laptop:
- **The solver** is a small mixed-integer program (~15 ingredients). Each solve takes tens of milliseconds.
- **The taste loop** fits a scikit-learn Gaussian process on tens of taste scores. That takes well under a second to a few seconds on a CPU. Building the candidate pool (about 30 solves) takes about a second. No GPU and no torch needed.
- **Imputation** is a nearest-neighbour or GP fit on a few dozen foods: milliseconds.
- **The LLM** is an API call, so the compute happens on the provider's side. It costs a little per call, and the app falls back to a rules parser without a key.
- **Hosting:** Streamlit Community Cloud is free and enough for the demo.

Colab is handy for a shared exploration notebook, but it isn't needed. Code that runs in the app should live in this repo, not in notebooks.
