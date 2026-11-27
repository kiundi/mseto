# Mseto

**An AI blend designer for affordable Kenyan protein foods.** Small millers, food SMEs and school-meal suppliers pick a product (e.g. school uji flour), their ingredients and prices. Mseto finds the cheapest blend of local cereals and legumes that meets nutrition and protein-quality targets, cooks like a familiar Kenyan food, and fits a price per serving.

> ⚠️ `data/ingredients_sample.csv` contains **placeholder numbers**. Do not quote any output until the data workstream replaces them with sourced values.

## Quickstart
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest -q                               # 20 pass, 4 "xfail" = open tasks
streamlit run app/streamlit_app.py      # opens http://localhost:8501
```

## How the pieces fit
```
data/ingredients*.csv ──► mseto/data_loader.py ──┐
templates/*.yaml ────────────────────────────────┤
                                                 ▼
                                    mseto/solver.py  (LP/MIP, PuLP)
                                    mseto/nutrition.py (DIAAS, phytate)
                                                 │  result dict (RESULT_SCHEMA)
                         ┌───────────────────────┴───────────────┐
                         ▼                                       ▼
                 app/streamlit_app.py                  mseto/specsheet.py (+ optional LLM)
```

| Folder | Owner | Contents |
|---|---|---|
| `data/` | Data | Ingredient table + data dictionary |
| `templates/` | Product | Product targets and Track 3 rules |
| `mseto/solver.py`, `nutrition.py` | Optimization | The model |
| `app/`, `mseto/specsheet.py` | App | UI and spec sheet |
| `tests/` | Everyone | Contract tests: your green light for merging |

See **[TASKS.md](TASKS.md)** for the task board and **[CONTRIBUTING.md](CONTRIBUTING.md)** for the git workflow.

## Do we need heavy compute?
No. Everything here runs on an ordinary laptop:
- **The solver** is a linear program with ~15–50 variables. It solves in milliseconds; the whole test suite takes about a second.
- **Bayesian optimization** (stretch) fits a small model on tens of taste scores. That takes seconds on a CPU.
- **The LLM** (optional) is an API call, so the compute happens on the provider's side. It costs a little per call, and the app works without it.
- **Hosting:** Streamlit Community Cloud is free and enough for the demo.

Colab is handy for a shared exploration notebook (e.g. poking at the KFCT Excel), but it isn't needed. Code that runs in the app should live in this repo, not in notebooks.
