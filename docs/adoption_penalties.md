# Adoption penalties (tasks P2 and O6)

**This is a heuristic, not a measured model.** It nudges the optimizer away from blends that
people may reject (beany taste, flatulence) without making them impossible. Calibrate it with
real taste-panel data (P4) before relying on it.

## Formula

For each legume ingredient *i* with share *x_i*:

    risk_i = flavour_risk(process_i) + flatulence_risk(process_i)
    objective = cost_per_kg + w * sum_i x_i * risk_i

| Process | Beany-flavour risk | Flatulence risk | Why |
|---|---|---|---|
| raw | 1.0 | 1.0 | Reference: whole dry beans |
| precooked | 0.5 | 0.6 | Cooking reduces beany volatiles and part of the oligosaccharides |
| roasted | 0.3 | 0.7 | Roasting masks beany notes with nutty ones; less effect on oligosaccharides |
| toasted (soy) | 0.4 | 0.6 | Heat treatment for urease also reduces beany flavour |

Cereals, sugar, oil, milk and premix have zero risk. The numbers are ordinal judgements, not data.

`w` (template key `adoption_weight`, KES/kg per unit risk; the app slider) is a trade-off dial:
`w = 0` is pure least cost (default). At `w = 20`, replacing 10% raw beans with precooked bean
flour is "worth" up to 0.1 × 0.9 × 20 = KES 1.8/kg.

## References to check
The project research report cites Lutomia et al. (2021) and Ayieko et al. (2024) on Kenyan
consumer acceptance of legume-enriched foods. These weights were **not** derived from those
papers; P should check them and adjust the table.

## Implementation
`mseto/solver.py`: `ADOPTION_RISK`, `adoption_risk()`, and the penalty term in `solve_shares()`.
Reported costs are always the real cost, never the penalised objective.
Test: `tests/test_solver.py::test_adoption_weight_lowers_raw_legume_share`.
