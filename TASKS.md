# Mseto: task board

## Status (28 Nov 2026)

**Done and tested (`pytest -q`: all green, no xfails):** O1-O7, D1-D6, A1-A4, A7, P1-P4,
P5 (deck + demo script), P6 (drafts). The app runs on real, sourced data (`data/SOURCES.md`)
with Nairobi, Kisumu and Uasin-Gishu prices.

**Needs a person (cannot be done from the repo):**
- **A5 Deploy:** connect the repo to Streamlit Community Cloud (share.streamlit.io → New app →
  `app/streamlit_app.py`, branch `main`). Optional: add `ANTHROPIC_API_KEY` under Secrets to turn
  on the LLM brief parser and explanation; without it the app uses the rules parser.
- **A6 WhatsApp bot** (stretch): needs an Africa's Talking or Twilio account.
- **P5 rehearsal:** one timed run of the demo script below.
- **P6:** fill in contact names and send the drafts in `docs/outreach.md`.
- **Data follow-ups:** supplier quotes for soy, milk powder, premix and processing (all flagged
  ASSUMPTION / LOW CONFIDENCE in `data/prices.csv`); a lab amino acid profile of local maize meal;
  a KS ISO 9648 tannin test of the finger millet used.
- **First real taste panel** (`docs/taste_panel.md`).

**How this is set up so you can work apart:** the code is split into four workstreams, and each owns its own files. They connect only through three **contracts**:

| Contract | File | Lets you work without waiting for… |
|---|---|---|
| Ingredient table format | `data/README.md`, `mseto/schema.py` (`REQUIRED_COLUMNS`) | Solver and UI use `ingredients_sample.csv` until real data lands |
| Product template format | `templates/*.yaml` (+ optional `exclude_ingredients`) | Solver reads whatever the templates say; `mseto/brief.py` patches templates only through its allowlist |
| Solver output format | `mseto/schema.py` (`RESULT_SCHEMA`), `examples/sample_result.json` | UI and spec sheet build against the example file |

**Rule:** change a contract only after telling the whole team, and in its own small PR. Everything else is yours to change freely.

**AI is part of the MVP, not an add-on.** Three learning components sit on top of the optimizer: the taste-learning loop (O7), amino acid imputation (D6) and the brief-to-template LLM (A4). Each has a working fallback, so the app always runs, and an `xfail` test that defines "done". See "Where the AI is" in the README.

Every task ends in a **checkable output**. "Done" means the output exists and `pytest -q` passes. Tasks marked ⭐ are MVP; the rest are stretch.

---

## 👤 D: Data engineer
Owns: `data/`, `scripts/build_ingredients.py`, `mseto/impute.py`, `tests/test_impute.py`

| # | Task | Output that proves it's done |
|---|---|---|
| D1 ⭐ | **Ingest KFCT 2018 for ~15 foods.** Download the Kenya Food Composition Tables Excel into `data/raw/` (git-ignored). Write `read_kfct()` to pull proximates, iron, zinc and phytate for: maize, sorghum, finger millet, beans, cowpea, green gram, pigeon pea, soy, groundnut, sugar, oil. Map each to an `id`. | `data/ingredients.csv` exists with ≥11 rows and `source = KFCT2018:<code>`. `pytest tests/test_data_contract.py` passes on it |
| D2 ⭐ | **Fill amino acids and digestibility.** KFCT only has amino acids for some foods. Use the USDA FoodData Central API (free key) for the rest. Add an `ileal_digestibility` value per food from literature. | Every food with protein >5 g has all 9 amino acids. `data/SOURCES.md` lists the source of each value (FDC id or paper) |
| D3 ⭐ | **Add process variants.** Add at least 3 processed rows (e.g. fermented maize, precooked bean flour, toasted soy) with adjusted phytate/digestibility and a higher cost covering processing. Use FAO/INFOODS PhyFoodComp and uPulses. | ≥3 variant rows; each adjustment is cited in `SOURCES.md` |
| D4 ⭐ | **Dated price table.** Collect retail and wholesale KES/kg for every ingredient (IFPRI monthly report, WFP/HDX, KAMIS website by hand, or your own market visit). | `data/prices.csv` with columns `id, county, market, price_kes_per_kg, date, source`. Nairobi is complete. `price_kes_per_kg` in `ingredients.csv` is filled from it |
| D6 ⭐ | **ML imputation of amino acids.** Implement `impute_amino_acids()` in `mseto/impute.py` (KNN or GP on proximates within the food group, with uncertainty). Run it in `build_ingredients.py` before the CSV is written, and add the `aa_imputed` flag. | `tests/test_impute.py` passes without `xfail` (hidden legume lysine within 15%, flagged). `data/aa_uncertainty.csv` is written; `SOURCES.md` names imputed cells |
| D5 | Prices for 2 more counties (e.g. Kilifi, Kisumu) + `load_prices(county)` helper | UI can switch county (coordinate with A) |

**Start with:** D1 for 3 foods end to end (download → CSV → tests green), then widen.

---

## 👤 O: Optimization lead
Owns: `mseto/solver.py`, `mseto/nutrition.py`, `mseto/bo.py`, `tests/test_solver.py`, `tests/test_bo.py`

The solver already works for nutrients, cost and the Track 3 filters, and `mseto/bo.py` already builds a pool of optimizer-approved candidate blends and a synthetic taste panel. Your job is the parts that make Mseto more than a calculator: protein quality, and a model that learns taste. Remove each `xfail` mark when you finish a task.

| # | Task | Output that proves it's done |
|---|---|---|
| O1 ⭐ | **Hand-check the solver.** In a spreadsheet or notebook, calculate a 70:30 maize:bean blend by hand (protein, energy, cost). Write a test that compares `build_result()` to your numbers. | `tests/test_hand_calc.py` passes; spreadsheet saved in `docs/` |
| O2 ⭐ | **DIAAS.** Implement `estimate_diaas()` (formula is in the docstring), then add the 9 linear amino acid constraints to `solve()` (formula is in the TODO comment). | `test_bean_only_is_limited_by_sulphur_amino_acids` and `test_diaas_constraint_is_met` pass without `xfail`. A maize-only blend reports `lys` as limiting |
| O3 ⭐ | **Phytate:zinc constraint.** Add the linear constraint (in the TODO). Check that the solver now pulls in premix or fermented variants. | `test_phytate_constraint_is_met` passes. Note in the PR what changed in the blend |
| O4 | **Max ingredients (MIP).** Binary `y_i`, `x_i ≤ y_i`, `Σy_i ≤ max_ingredients`. | `test_max_ingredients_respected` passes |
| O5 ⭐ | **Pareto sweep on DIAAS.** Change `pareto()` to sweep the DIAAS target (e.g. 0.60→1.00). Return results in the same schema. | A test asserts cost is non-decreasing as DIAAS rises. A can plot it |
| O6 | **Soft adoption penalties.** Add flavour-risk and flatulence penalties to the objective, using P2's spec and a weight parameter. | A test shows that raising the weight lowers the raw-legume share |
| O7 ⭐ | **Taste-learning loop (Bayesian optimization).** In `bo.propose_next()`, replace the random fallback with a scikit-learn `GaussianProcessRegressor` + expected improvement over `feasible_candidates()` (the recipe is in the docstring). Ax is optional. | `test_bo_beats_random` passes without `xfail`; `propose_next` also runs on `data/mock_panel.csv` (P4) |

---

## 👤 A: App and LLM
Owns: `app/`, `mseto/specsheet.py`, `mseto/brief.py`, `tests/test_app.py`, `tests/test_brief.py`

You never need the real solver. Load `examples/sample_result.json` while you design.

| # | Task | Output that proves it's done |
|---|---|---|
| A1 ⭐ | **Demo-quality layout.** Clean sidebar (template, Track 3 toggles, cost cap), metrics row, blend chart, constraint table with green/red status, placeholder-data banner. | Screenshot in the PR; `tests/test_app.py` passes |
| A2 ⭐ | **Pareto chart (plotly).** Cost per serving vs estimated DIAAS (protein until O5 lands). Highlight the selected blend. | Chart renders from `pareto()` output |
| A3 ⭐ | **Price-shock flow.** "Bean price +30%" button showing the blend before and after, side by side. | Works live; matches demo script step 4 |
| A4 ⭐ | **LLM brief → template + explanation.** (a) In `mseto/brief.py`, implement `make_llm_client()` and `_llm_patch()`: the LLM returns ONLY a JSON patch, which `validate_patch()` checks before use. It never produces nutrient values. The rules parser is already the no-key fallback. (b) Implement `explain_with_llm()` with `SYSTEM_PROMPT` (optional Kiswahili; never changes numbers; falls back to `render_markdown()`). | `test_llm_path_with_mocked_client` passes without `xfail`, plus a mocked test for the explanation; app works with and without `LLM_API_KEY` |
| A5 ⭐ | **Deploy.** Streamlit Community Cloud (free), connected to `main`. | Public demo URL in `README.md` |
| A7 ⭐ | **Taste-test tab polish.** The "Taste-test loop" tab works (history, simulate, propose, best-score chart vs random). Make it demo-quality: highlight the best blend, show predicted score ± uncertainty once O7 lands, export history, and upload real panel scores in `mock_panel.csv` format. | Screenshot in the PR; `tests/test_app.py` passes |
| A6 | WhatsApp bot "cheapest compliant blend this week" (Africa's Talking or Twilio sandbox) | Screen recording |

---

## 👤 P: Product, research and pitch
Owns: `templates/`, `docs/`, the pitch deck

| # | Task | Output that proves it's done |
|---|---|---|
| P1 ⭐ | **Finalize the two templates.** Check every number in `templates/*.yaml` against the research report (WFP Super Cereal Plus, KS 2839-3, ACRC KES 20). Add a source comment to each line. Confirm serving size with a caterer if possible. | Every numeric line has a `# source` comment; template tests pass |
| P2 | **Adoption penalty spec.** Write a one-page formula for flavour risk and flatulence risk (e.g. a penalty per % raw legume, reduced by roasting/precooking), citing Lutomia 2021 and Ayieko 2024. Be explicit that it's a heuristic. | `docs/adoption_penalties.md` that O can implement directly |
| P3 ⭐ | **Re-run the worked example on real data** once D1–D4 land. Record the final numbers for the pitch. | `docs/worked_example.md` with real KFCT values and dated prices |
| P4 ⭐ | **Taste-panel protocol + mock data.** 9-point hedonic scale, adults only (ethics), 3 recipes per round × 10 tasters. Write mock scores for O7, and check that the synthetic taster in `bo.simulate_panel` / `bo.taste_liking` behaves sensibly (sugar sweet spot, processed > raw legumes, beany penalty); propose changes to its weights if not. | `docs/taste_panel.md` + `data/mock_panel.csv` (columns: one per ingredient id with shares, `score`, `round`, `taster_id`) + a short note on the simulator check |
| P5 ⭐ | **Pitch deck + 4-minute demo script**, then rehearse with the live app. | Deck file + one timed rehearsal |
| P6 | **Partner outreach.** One-pager + emails to JKUAT food science, KIRDI, Food4Education, OnlyPlants. | Emails sent; replies logged in `docs/outreach.md` |

---

## Integration milestones (when you meet)

| Meetup | Goal | Check |
|---|---|---|
| **M1: Setup** (first meeting) | Everyone has cloned the repo, can run `pytest` and `streamlit run`, and has picked their first task | All 4 laptops show green tests and the app |
| **M2: Real data in** | D1–D2 and D6 merged. O2 merged. A1 merged. P1 and P4 merged | The app runs on `ingredients.csv` (not the sample) and shows a DIAAS number. `propose_next` runs on `data/mock_panel.csv` and returns 3 blends |
| **M3: MVP complete** | All ⭐ tasks merged (incl. O7, A4, A7); app deployed | Run the full demo script below, including the taste loop, on the deployed URL with no errors |
| **M4: Polish** | Stretch tasks, rehearsal | Timed demo ≤4 min |

---

## Demo script (4 minutes)

| Step | Time | What happens on screen | What we say |
|---|---|---|---|
| 1. Problem | 0:30 | Title slide | Protein-rich flours cost too much and taste unfamiliar; small millers can't afford a food technologist |
| 2. Brief | 0:30 | Type *"cheap uji for nursery kids, under 10 bob a cup, no soy"* in **Describe your product** | The AI reads a plain brief into a checked template: infant product, KES 10 cap, soy excluded → KES 9.90 per serving with milk and groundnut |
| 3. Blend + checks | 0:40 | **Blend designer** tab: metrics, blend chart, all-green constraint table | The optimizer *guarantees* nutrition and price. The AI never does the maths |
| 4. Price shock | 0:30 | Clear the brief, pick *School uji flour*, then **Price shock → Apply +30%** on soy flour | The blend re-optimizes in a second: pigeon pea replaces part of the soy, cost KES 4.55 → 4.93 per serving, every check still green |
| 5. Taste loop | 1:00 | **Taste-test loop** tab: press **Simulate a panel round** 3 times | Each round, the model learns from 3 tastings and proposes better blends, only from optimizer-approved ones. Best score climbs faster than random picks. (Synthetic panel, clearly labelled) |
| 6. Spec sheet | 0:30 | Back to tab 1, spec sheet (LLM explanation if a key is set) | A spec sheet the miller can take to KEBS or a lab |
| 7. Close | 0:20 | Ask slide | Partners: a real taste panel, and pilot millers |
