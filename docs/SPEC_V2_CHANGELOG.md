# Spec changes (v2)

One line per change that alters what gets built, with the reason. Git has the full diff.

The v2 spec was drafted on 2026-12-11 from three checks run on Cal's machine that day: the skeleton service returns skeletons for v117 root ids, six cells measured at both versions, and the cohort counts. It was reviewed once before the build, with a second set of checks run on Cal's machine, and the accepted fixes are part of it. Its text at the start of the build is the baseline. The reasons behind it are in the spec's Decisions table.

Changes since the baseline, newest first. Format: `- YYYY-MM-DD — what changed. Why.`

- 2026-12-15 — §8: the morphology endpoint also says whether each point has a match in the other version, cells say whether their skeletons are in the image and the list can filter on it, and `dendrometer microns` copies those skeletons into results/microns/skeletons/. The viewer colors points kept, added or removed from the first, and offers only cells it can draw from the second.
- 2026-12-14 — §8: run_cell takes the cell's cohort row, not only its nucleus id. It needs both root ids to fetch the skeletons and both strategies for the result.
- 2026-12-14 — §5, §7 and §12: a removed v117 piece attached straight to the soma is coded dendrite. The carry rule gave it no compartment, and the survey found such pieces in 547 of the 2,158 measured cells (median 14 µm).
- 2026-12-14 — §5, §6, §7, §8, §10, §11, §12 and D20: v117 is measured with v1926's compartment codes, carried over by position. The survey found the service gives no axon codes for 1,016 v117 skeletons and codes everything in them as dendrite, which inflated their v117 dendrite length.
- 2026-12-14 — §3.2, §4, §6, §7, §8, §12 and D21: the nine cells whose v117 skeleton is a single point with no soma are counted, not measured, and soma shift is dropped as a check. It is zero for every cell, because both skeletons are rooted at the nucleus.
- 2026-12-14 — §6: cells with no axon points at v1926 are left out of the axon summaries. 37 of them have an axon strategy and would show as a false zero.
- 2026-12-14 — §3.4: rewritten from the survey of all 4,266 skeletons. The root is always the last row, a skeleton has at most one axon stem, and 1,016 v117 and 67 v1926 skeletons have no axon points.
- 2026-12-14 — D19: reason rewritten; the distance stays 0.5 µm. Across the whole cohort exact matching has a slightly smaller gap, so the five-cell result did not hold, but exact matching overcounts removed length.
- 2026-12-12 — §3.3: a skeleton that differs from its manifest row is listed in failures.csv and not saved; failures.csv is committed; a skeleton served without a radius is cached with NaN. The fetch needed a rule for a checksum mismatch and a home for "failures listed", and one v117 skeleton came with no radius.
- 2026-12-12 — §3.2: recorded the strategy split of the 2,167 cohort cells and the 4,266 skeletons the fetch needs. Phase 0 built the cohort from the whole tables, and every earlier count held.
- 2026-12-12 — §8 and D18: the fetch script also pins cloud-volume 12.16.2. caveclient's skeleton calls fail without it, and caveclient doesn't install it.
- 2026-12-12 — §3.3 and §7: skeleton version pinned to 4 and named on every call. It is caveclient 8.3.0's built-in default, so the earlier checks already used it, and Phase 0 reproduced all twelve §7 rows with it.
- 2026-12-11 — §3.5 settled: skeletons may be committed as fixtures and shipped in the image, with the citation and link shown wherever the data appears. MICrONS data is CC BY 4.0, and Phase 0 read the terms and the citation policy.
