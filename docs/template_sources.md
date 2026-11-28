# Template sources (task P1)

Every number in `templates/*.yaml` is either cited below or marked **ASSUMPTION** in the file.

| Source | Used for |
|---|---|
| **UNICEF Supply Catalogue, Super Cereal Plus (CSB++) specification**; **USAID Super Cereal Plus commodity specification (2016)** | Infant porridge: energy ≥ 400 kcal (USAID: 410), protein ≥ 16 g, fat ≥ 9 g, all per 100 g **dry matter** |
| **Codex CXG 8-1991 (rev. 2013)**, Guidelines on Formulated Complementary Foods for Older Infants and Young Children, §6.5.2 | Infant porridge: dietary fibre ≤ 5 g/100 g dry weight |
| **KS 2839-3:2023**, Blended flour, Part 3: maize and millet, Table 1 | Tannin ≤ 0.3% m/m (both templates) |
| **KS 2839-3:2023 Annex A** | Premix design and its 0.5% cap (zinc 40-80 mg/kg, iron ≥ 20 mg/kg) |
| **WHO/FAO 2004**, Vitamin and mineral requirements in human nutrition (zinc chapter) | Phytate:zinc molar ratio < 15 |
| **FAO 2013**, Dietary protein quality evaluation in human nutrition (Food and Nutrition Paper 92) | Amino acid scoring patterns; DIAAS ≥ 0.75 = "good" protein (school uji target) |

## Decisions worth knowing

- **Dry matter vs as-is.** The specifications above are per 100 g dry matter; food tables are
  per 100 g as eaten. The templates list these nutrients under `dry_matter_basis`, and the solver
  converts exactly (the constraint stays linear).
- **Fibre.** Food tables report *total dietary fibre*. The USAID 2.9% and KS 2839-3 5% limits
  are *crude* fibre, a different and much smaller measure, so they are not used. Codex's dietary
  fibre limit applies to the infant product only, so school uji has no fibre cap.
- **The infant product needs milk.** With local cereals and whole-seed legume flours alone, the
  Codex fibre limit cannot be met (the cheapest blend needs about 6.5 g/100 g DM). Adding
  skimmed milk powder (0 fibre, high lysine) makes it feasible: the optimizer's answer is close
  to corn-soy-milk, the formula of Super Cereal Plus.
- **School uji targets** (energy 380, protein 14, fat 6 per 100 g DM) are relaxed design targets,
  not a standard. Kenyan standards set no protein minimum for blended flours.
- **Cost caps and serving sizes** are design assumptions to confirm with caterers and partners.
  The KES 20 per-plate parent ceiling (ACRC, Dec 2025) comes from the project research report
  and was not re-verified.
