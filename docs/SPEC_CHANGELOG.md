# Spec changes

One line per change that alters what gets built, with the reason. Git has the full diff.

The spec was drafted from 2026-11-04 to 2026-11-27, while checking the lab's tables, the paper's source data, and sample files from NeuroMorpho.Org. It was reviewed once before the build, and the accepted fixes are part of it. Its text at the start of the build is the baseline. The reasons behind it are in the spec's Decisions table.

Changes since the baseline, newest first. Format: `- YYYY-MM-DD — what changed. Why.`

- 2026-11-28 — The fixture set includes neuron 318, a surface neuron outside the cohort. Its original file was already checked by hand against the lab's table, and that check doesn't depend on cohort membership.
- 2026-11-27 — The snapshot leaves out neuron 1192, which is in the cohort, so it holds 2,465 neurons and Tier 4b runs on 1,870. NeuroMorpho stores that neuron as two reconstructions, and neither matches the lab's row.
