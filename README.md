# Mseto

**An AI blend designer for affordable Kenyan protein foods.** Small millers, food SMEs and school-meal suppliers describe the product they want (e.g. *"cheap uji for nursery kids, under 10 bob a cup, no soy"*). Mseto finds the cheapest blend of local cereals and legumes that meets nutrition and protein-quality targets, cooks like a familiar Kenyan food and fits a price per serving. It then learns which of those blends people like best in a few taste-panel rounds.

> ⚠️ `data/ingredients_sample.csv` contains **placeholder numbers**. Do not quote any output until the data workstream replaces them with sourced values.

## Quickstart
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -q                               # 41 pass, 7 "xfail" = open tasks
streamlit run app/streamlit_app.py      # opens http://localhost:8501
```

## Where the AI is
Mseto uses each technique for the job it is good at. The optimizer gives guarantees; the learning components handle what can't be written down as a formula.

| Component | File | What it does | What it never does |
|---|---|---|---|
| **Optimizer** (linear program) | `mseto/solver.py` | *Guarantees* nutrition targets, Track 3 rules and price per serving | Guess. Every blend it returns is checked against every constraint |
| **Taste-learning loop** (Bayesian optimization, Gaussian process) | `mseto/bo.py` | Learns what people like from a few rounds of 3 tastings and proposes the next blends to try. It searches **only among optimizer-approved blends**, so taste never trades away nutrition or price | Propose a blend that fails a constraint |
| **ML imputation** (KNN / GP) | `mseto/impute.py` | Fills amino acid gaps in the food tables from similar foods, with an uncertainty per value and an `aa_imputed` flag | Overwrite a measured value |
| **LLM** | `mseto/brief.py`, `mseto/specsheet.py` | Turns a plain-language brief into a template patch, checked against a strict allowlist, and explains results in plain English or Kiswahili | Compute or invent nutrient numbers |

Each component has a working fallback (random proposals, a regex brief parser, a template spec sheet), so the demo runs with no API key and no network. The `xfail` tests in `tests/` define when each model is "done"; see [TASKS.md](TASKS.md) (O7, D6, A4).

> The taste scores in the app come from a **synthetic** panel (`bo.simulate_panel`) until a real panel runs. They are for demonstrating the loop, not evidence of liking.

## How the pieces fit
```
"cheap uji, under 10 bob, no soy" ──► mseto/brief.py (LLM or rules → validated patch)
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
- **The solver** is a linear program with ~15–50 variables. It solves in milliseconds; the whole test suite takes about a second.
- **The taste loop** fits a scikit-learn Gaussian process on tens of taste scores. That takes well under a second to a few seconds on a CPU. Building the candidate pool (about 30 LP solves) takes about half a second. No GPU and no torch needed.
- **Imputation** is a nearest-neighbour or GP fit on a few dozen foods: milliseconds.
- **The LLM** is an API call, so the compute happens on the provider's side. It costs a little per call, and the app falls back to a rules parser without a key.
- **Hosting:** Streamlit Community Cloud is free and enough for the demo.

Colab is handy for a shared exploration notebook (e.g. poking at the KFCT Excel), but it isn't needed. Code that runs in the app should live in this repo, not in notebooks.
