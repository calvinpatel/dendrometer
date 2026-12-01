# Spec changes

One line per change that alters what gets built, with the reason. Git has the full diff.

The spec was drafted from 2026-11-04 to 2026-11-27, while checking the lab's tables, the paper's source data, and sample files from NeuroMorpho.Org. It was reviewed once before the build, and the accepted fixes are part of it. Its text at the start of the build is the baseline. The reasons behind it are in the spec's Decisions table.

Changes since the baseline, newest first. Format: `- YYYY-MM-DD — what changed. Why.`

- 2026-12-01 — `compute_all` takes the folder of SWC files (`data/snapshot/swc`), not the snapshot folder. The snapshot folder also holds NeuroMorpho's measurements, so the function is pointed at the SWC files directly.
- 2026-11-30 — Tier 2 no longer judges counts against the lab's table; they are reported, like lengths. NeuroMorpho's files differ from the lab's reconstructions in at least one count for 101 of 2,465 neurons, and NeuroMorpho's own published counts show the same 101, so the difference is in the files and not the metrics.
- 2026-11-30 — A dendrite attached to a side soma point is a stem, with path distance measured from the root through that point. Two snapshot files have this shape, and the rule matches NeuroMorpho's value for neuron 1185.
- 2026-11-28 — The fixture set includes neuron 318, a surface neuron outside the cohort. Its original file was already checked by hand against the lab's table, and that check doesn't depend on cohort membership.
- 2026-11-27 — The snapshot leaves out neuron 1192, which is in the cohort, so it holds 2,465 neurons and Tier 4b runs on 1,870. NeuroMorpho stores that neuron as two reconstructions, and neither matches the lab's row.
