# Mseto: task board

**How this is set up so you can work apart:** the code is split into four workstreams, and each owns its own files. They connect only through three **contracts**:

| Contract | File | Lets you work without waiting for… |
|---|---|---|
| Ingredient table format | `data/README.md`, `mseto/schema.py` (`REQUIRED_COLUMNS`) | Solver and UI use `ingredients_sample.csv` until real data lands |
| Product template format | `templates/*.yaml` | Solver reads whatever the templates say |
| Solver output format | `mseto/schema.py` (`RESULT_SCHEMA`), `examples/sample_result.json` | UI and spec sheet build against the example file |

**Rule:** change a contract only after telling the whole team, and in its own small PR. Everything else is yours to change freely.

Every task ends in a **checkable output**. "Done" means the output exists and `pytest -q` passes. Tasks marked ⭐ are MVP; the rest are stretch.

---

## 👤 D: Data engineer
Owns: `data/`, `scripts/build_ingredients.py`

| # | Task | Output that proves it's done |
|---|---|---|
| D1 ⭐ | **Ingest KFCT 2018 for ~15 foods.** Download the Kenya Food Composition Tables Excel into `data/raw/` (git-ignored). Write `read_kfct()` to pull proximates, iron, zinc and phytate for: maize, sorghum, finger millet, beans, cowpea, green gram, pigeon pea, soy, groundnut, sugar, oil. Map each to an `id`. | `data/ingredients.csv` exists with ≥11 rows and `source = KFCT2018:<code>`. `pytest tests/test_data_contract.py` passes on it |
| D2 ⭐ | **Fill amino acids and digestibility.** KFCT only has amino acids for some foods. Use the USDA FoodData Central API (free key) for the rest. Add an `ileal_digestibility` value per food from literature. | Every food with protein >5 g has all 9 amino acids. `data/SOURCES.md` lists the source of each value (FDC id or paper) |
| D3 ⭐ | **Add process variants.** Add at least 3 processed rows (e.g. fermented maize, precooked bean flour, toasted soy) with adjusted phytate/digestibility and a higher cost covering processing. Use FAO/INFOODS PhyFoodComp and uPulses. | ≥3 variant rows; each adjustment is cited in `SOURCES.md` |
| D4 ⭐ | **Dated price table.** Collect retail and wholesale KES/kg for every ingredient (IFPRI monthly report, WFP/HDX, KAMIS website by hand, or your own market visit). | `data/prices.csv` with columns `id, county, market, price_kes_per_kg, date, source`. Nairobi is complete. `price_kes_per_kg` in `ingredients.csv` is filled from it |
| D5 | Prices for 2 more counties (e.g. Kilifi, Kisumu) + `load_prices(county)` helper | UI can switch county (coordinate with A) |

**Start with:** D1 for 3 foods end to end (download → CSV → tests green), then widen.

---

## 👤 O: Optimization lead
Owns: `mseto/solver.py`, `mseto/nutrition.py`, `tests/test_solver.py`

The solver already works for nutrients, cost and the Track 3 filters. Your job is the parts that make Mseto more than a calculator. Remove each `xfail` mark when you finish a task.

| # | Task | Output that proves it's done |
|---|---|---|
| O1 ⭐ | **Hand-check the solver.** In a spreadsheet or notebook, calculate a 70:30 maize:bean blend by hand (protein, energy, cost). Write a test that compares `build_result()` to your numbers. | `tests/test_hand_calc.py` passes; spreadsheet saved in `docs/` |
| O2 ⭐ | **DIAAS.** Implement `estimate_diaas()` (formula is in the docstring), then add the 9 linear amino acid constraints to `solve()` (formula is in the TODO comment). | `test_bean_only_is_limited_by_sulphur_amino_acids` and `test_diaas_constraint_is_met` pass without `xfail`. A maize-only blend reports `lys` as limiting |
| O3 ⭐ | **Phytate:zinc constraint.** Add the linear constraint (in the TODO). Check that the solver now pulls in premix or fermented variants. | `test_phytate_constraint_is_met` passes. Note in the PR what changed in the blend |
| O4 ⭐ | **Max ingredients (MIP).** Binary `y_i`, `x_i ≤ y_i`, `Σy_i ≤ max_ingredients`. | `test_max_ingredients_respected` passes |
| O5 ⭐ | **Pareto sweep on DIAAS.** Change `pareto()` to sweep the DIAAS target (e.g. 0.60→1.00). Return results in the same schema. | A test asserts cost is non-decreasing as DIAAS rises. A can plot it |
| O6 | **Soft adoption penalties.** Add flavour-risk and flatulence penalties to the objective, using P2's spec and a weight parameter. | A test shows that raising the weight lowers the raw-legume share |
| O7 | **Bayesian optimization loop (Ax).** Given P4's mock panel scores, propose the next 3 recipes inside the feasible region. | `mseto/bo.py` + a test using `data/mock_panel.csv` |

---

## 👤 A: App and LLM
Owns: `app/`, `mseto/specsheet.py`, `tests/test_app.py`

You never need the real solver. Load `examples/sample_result.json` while you design.

| # | Task | Output that proves it's done |
|---|---|---|
| A1 ⭐ | **Demo-quality layout.** Clean sidebar (template, Track 3 toggles, cost cap), metrics row, blend chart, constraint table with green/red status, placeholder-data banner. | Screenshot in the PR; `tests/test_app.py` passes |
| A2 ⭐ | **Pareto chart (plotly).** Cost per serving vs estimated DIAAS (protein until O5 lands). Highlight the selected blend. | Chart renders from `pareto()` output |
| A3 ⭐ | **Price-shock flow.** "Bean price +30%" button showing the blend before and after, side by side. | Works live; matches demo script step 5 |
| A4 | **LLM explanation.** Implement `explain_with_llm()` with `SYSTEM_PROMPT`. Optional Kiswahili. It must never change numbers. Fall back to `render_markdown()` when there's no key. | A test with a mocked API response; app works with and without `LLM_API_KEY` |
| A5 ⭐ | **Deploy.** Streamlit Community Cloud (free), connected to `main`. | Public demo URL in `README.md` |
| A6 | WhatsApp bot "cheapest compliant blend this week" (Africa's Talking or Twilio sandbox) | Screen recording |

---

## 👤 P: Product, research and pitch
Owns: `templates/`, `docs/`, the pitch deck

| # | Task | Output that proves it's done |
|---|---|---|
| P1 ⭐ | **Finalize the two templates.** Check every number in `templates/*.yaml` against the research report (WFP Super Cereal Plus, KS 2839-3, ACRC KES 20). Add a source comment to each line. Confirm serving size with a caterer if possible. | Every numeric line has a `# source` comment; template tests pass |
| P2 | **Adoption penalty spec.** Write a one-page formula for flavour risk and flatulence risk (e.g. a penalty per % raw legume, reduced by roasting/precooking), citing Lutomia 2021 and Ayieko 2024. Be explicit that it's a heuristic. | `docs/adoption_penalties.md` that O can implement directly |
| P3 ⭐ | **Re-run the worked example on real data** once D1–D4 land. Record the final numbers for the pitch. | `docs/worked_example.md` with real KFCT values and dated prices |
| P4 | **Taste-panel protocol + mock data.** 9-point hedonic scale, adults only (ethics), 5 recipes × 10 tasters. Create realistic mock scores for O7. | `docs/taste_panel.md` + `data/mock_panel.csv` |
| P5 ⭐ | **Pitch deck + 4-minute demo script**, then rehearse with the live app. | Deck file + one timed rehearsal |
| P6 | **Partner outreach.** One-pager + emails to JKUAT food science, KIRDI, Food4Education, OnlyPlants. | Emails sent; replies logged in `docs/outreach.md` |

---

## Integration milestones (when you meet)

| Meetup | Goal | Check |
|---|---|---|
| **M1: Setup** (first meeting) | Everyone has cloned the repo, can run `pytest` and `streamlit run`, and has picked their first task | All 4 laptops show green tests and the app |
| **M2: Real data in** | D1–D2 merged. O2 merged. A1 merged. P1 merged | The app runs on `ingredients.csv` (not the sample) and shows a DIAAS number |
| **M3: MVP complete** | All ⭐ tasks merged; app deployed | Run the full demo script on the deployed URL with no errors |
| **M4: Polish** | Stretch tasks, rehearsal | Timed demo ≤4 min |
