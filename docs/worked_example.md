# Worked example on real data (task P3)

Data: `data/ingredients.csv` (KFCT 2018, USDA FDC, PhyFoodComp, FAO/WHO) and Nairobi prices from
`data/prices.csv` (KAMIS and WFP medians, 90 days to late November 2026). Sources and caveats:
[data/SOURCES.md](../data/SOURCES.md). Regenerate any number here by running the app or
`solve(load_ingredients(county="Nairobi"), load_template(...))`.

> Protein-quality scores are **estimates** (one digestibility value per food). Soy, milk powder,
> premix and processing costs are low-confidence prices. A real product needs lab testing and
> supplier quotes before any number is quoted outside a demo.

## 1. School uji flour (50 g serving)

| Ingredient | % of blend |
|---|---|
| Maize flour (sifted, fortified) | 79.2 |
| Soy flour (full-fat, toasted) | 20.8 |

| Result | Value | Target |
|---|---|---|
| Cost per serving | **KES 4.55** | ≤ 10 |
| Cost per kg | KES 91.00 | |
| Energy | 418 kcal/100 g DM | ≥ 380 |
| Protein | 14.8 g/100 g DM | ≥ 14 |
| Fat | 7.4 g/100 g DM | ≥ 6 |
| DIAAS (est., older child) | 0.75, limited by lysine | ≥ 0.75 |
| Phytate:zinc molar ratio | 13.7 | < 15 |

**Price shock, soy +30%:** the blend re-optimizes to maize 76.4%, soy 13.8%, precooked pigeon
pea 9.8%, and the cost rises to **KES 4.93** per serving (+0.38).

**County:** Kisumu KES 4.32, Uasin-Gishu KES 4.48, Nairobi KES 4.55 per serving.

**Cost of protein quality (DIAAS sweep):** 0.60 → KES 4.34; 0.75 → 4.55; 0.90 → 5.14;
1.00 → 6.22 per serving.

## 2. Complementary porridge, 6-23 months (40 g serving)

| Ingredient | % of blend |
|---|---|
| Maize flour (sifted, fortified) | 59.4 |
| Soy flour (full-fat, toasted) | 19.8 |
| Sugar | 10.0 |
| Skimmed milk powder | 8.5 |
| Vegetable oil (sunflower) | 2.3 |

| Result | Value | Target (source) |
|---|---|---|
| Cost per serving | **KES 7.08** | ≤ 12 (assumption) |
| Energy | 427 kcal/100 g DM | ≥ 400 (Super Cereal Plus) |
| Protein | 16.0 g/100 g DM | ≥ 16 (Super Cereal Plus) |
| Fat | 9.0 g/100 g DM | ≥ 9 (Super Cereal Plus) |
| Dietary fibre | 5.0 g/100 g DM | ≤ 5 (Codex CXG 8-1991) |
| DIAAS (est., child 6 m-3 y) | 0.854, limited by lysine | ≥ 0.85 |
| Phytate:zinc molar ratio | 12.4 | < 15 (WHO/FAO 2004) |

**Finding:** the optimizer independently arrives at a corn-soy-milk blend, the formula of
WFP/UNICEF Super Cereal Plus. Without milk powder, no blend of the local cereals and legumes
meets the Codex fibre limit (the problem is infeasible), because the food tables report whole-seed
legumes at 14-22 g dietary fibre per 100 g.

**County:** Kisumu KES 6.94, Uasin-Gishu KES 7.03, Nairobi KES 7.08.

## 3. The demo brief

*"cheap uji for nursery kids, under 10 bob a cup, no soy"* is read as: complementary porridge
template, cost cap KES 10, soy excluded. Result: maize 66.5%, skimmed milk powder 17.9%,
roasted groundnut 10.0%, precooked cowpea 4.6%, oil 1.0%, at **KES 9.90** per serving
(DIAAS 0.93, phytate:zinc 12.4). So avoiding soy costs about KES 2.80 more per serving. Under
KES 8 it is infeasible, and the app says so and shows the real minimum.

## 4. Taste loop (synthetic panel)

On 10 random starts, picking the next 3 blends with the Gaussian-process model gave a best
mean score of **7.70 / 9 after 8 rounds**, against 7.11 for 3 random optimizer-approved blends
per round. The model won 9 of 10 runs and tied 1. After 3 rounds: 7.18 vs 6.81. These scores
come from the synthetic taster in `mseto/bo.py`, not from people.
