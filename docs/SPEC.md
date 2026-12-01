# Dendrometer — Spec

Last changed 2026-12-01 · Changes: [`SPEC_CHANGELOG.md`](./SPEC_CHANGELOG.md)

---

## 0. Summary

Dendrometer is a Python toolkit and web service that measures the shape of neurons from SWC reconstructions. Version 1 computes a set of core morphology metrics, proves them correct against published reference values, reproduces the D1 vs. D2 medium spiny neuron comparison from the Yang Lab dendritome study (Park et al., *Nature Neuroscience*, 2025), and serves the results through an HTTP API and an interactive 3D viewer.

- **Status:** baseline for the build. It changes only when the build proves it wrong. Each change is made in place, with one line in the changelog.
- **Owner:** Calvin Patel.
- **Authorship:** Cal primarily writes the code. Claude Code assists on request.
- **Timebox:** three weeks from the start of Week 1, plus a short data phase before it (§9).

## 1. Scope

**v1 goals**

1. Load SWC files into a validated, typed morphology model, reporting problems per file instead of crashing.
2. Compute the metrics in §4 for every neuron in the dataset.
3. Prove each metric correct using the validation tiers in §5.
4. Reproduce the published D1 vs. D2 comparison on the P56 caudoputamen cohort (§3.4).
5. Serve metrics and morphologies through an API and a 3D viewer, containerized, tested in CI, and deployed.
6. Make the whole result reproducible from a fresh clone with three commands: install, fetch, run.

**Non-goals for v1**

- Tracing neurons from images, or working with image data at all
- Electron-microscopy data (MICrONS)
- Machine learning
- Replicating all 31 features from the lab's analysis
- The subregion comparisons and the Huntington's disease comparison (stretch goals, §10)
- Publishing to PyPI, user accounts, or a database

## 2. Glossary

- **SWC:** a plain-text format for neuron reconstructions. Each row is one point: `id type x y z radius parent`, where `parent` is `-1` for the root.
- **Soma:** the cell body, and the root of the tree.
- **Segment:** the straight line between a point and its parent.
- **Stem:** a dendrite leaving the soma.
- **Bifurcation:** a point with exactly two children. A point with more than two is a **multifurcation**.
- **Tip:** a point with no children.
- **Branch:** the stretch of tree between two consecutive points that are each a soma, bifurcation, multifurcation, or tip.
- **Branch order:** the number of bifurcations between the soma and a branch. Stems are order 0, and each bifurcation adds 1 to its daughter branches.
- **Path distance:** distance from the soma measured along the tree. **Euclidean distance** is the straight-line distance.
- **Sholl analysis:** counting how many times the dendrites cross concentric spheres centered on the soma, as a function of sphere radius. The resulting curve is the **Sholl profile**.
- **MSN:** medium spiny neuron, the main neuron type of the striatum. **D1** and **D2** MSNs express different dopamine receptors.
- **CP:** caudoputamen (dorsal striatum), divided here into rostral, intermediate, and caudal parts (**CPr**, **CPi**, **CPc**).
- **Surface neuron:** a neuron near the cut surface of a tissue section, whose dendrites may be truncated by sectioning.

## 3. Data

### 3.1 Sources

| Source | Contents | Used for |
|---|---|---|
| NeuroMorpho.Org, archive `Yang_XW` | Each neuron's reconstruction as a standardized SWC file, and NeuroMorpho's own measurements of it | Input morphologies; reference values (Tier 2) |
| NeuroMorpho.Org original files, downloaded by hand | The lab's final reconstruction of a few neurons, before standardization | Fixtures for the exact check against the lab's table (Tier 2) |
| Brain Image Library (BIL) reconstruction datasets, one per brain | The deposit of record for the same reconstructions | Citation; not fetched in v1 |
| Park et al. (2025) Source Data workbook (`41593_2025_2085_MOESM13_ESM.xlsx`) | The BIL location of every reconstruction (2,534 at P56, 1,299 at 12 months); each mouse's age, sex, and genotype | Labels; provenance |
| Park et al. (2025) Source Data for Fig. 3 (`41593_2025_2085_MOESM4_ESM.xlsx`) | Published F statistics, p-values, and adjusted p-values for D1 vs. D2: 31 features, overall, per subregion, and per community | Reference values for the statistics code (Tier 4a) |
| Park et al. (2025) Source Data for Extended Data Fig. 3 (`41593_2025_2085_MOESM8_ESM.xlsx`) | Published test statistics and p-values for the three subregion comparisons: 31 features each, overall and per brain | Stretch goal only |
| Lab repo, `data/morpho_2466CPneurons_with_community.csv` | Per-neuron morphometrics, D1/D2 type, and striatal subregion and community for all 2,466 P56 neurons | Reference values (Tier 2); labels; cohort |
| Lab repo, `data/2466CPneurons_with_standardized_z.csv` | Each P56 neuron's standardized soma-to-surface depth | Cohort (surface exclusion) |
| Lab repo, `data/all_htme_brains_with_registration_all.csv` | The same information for 1,296 12-month wild-type and HD neurons | Stretch goal only |

The BIL deposit and NeuroMorpho.Org are both licensed CC BY 4.0, which allows copying and redistribution with attribution. The README and the fixtures folder carry the license and the three citations NeuroMorpho asks for, plus the BIL dataset:

1. The original paper: Park et al., *Nature Neuroscience* (2025).
2. NeuroMorpho.Org (RRID:SCR_002145).
3. Tecuatl C, Ljungquist B, Ascoli GA (2024). Accelerating the continuous community sharing of digital neuromorphology data. *FASEB BioAdvances* 6(7):207–221. doi:10.1096/fba.2024-00048

### 3.2 Snapshot

A fetch script downloads two things from NeuroMorpho.Org for 2,465 of the 2,466 P56 neurons in the lab's table: the standardized SWC file, and NeuroMorpho's measurements of it (decisions D9 and D10). It writes them to `data/snapshot/`.

The one neuron left out is `1192_TME07-1_30x_Str_06B_xyz-5091-4511-103`, a D2 neuron in CPc that is in the cohort. NeuroMorpho holds it as two reconstructions, named with `_a` and `_b` on the end. Neither one matches the lab's row, and neither do the two added together. It returns when the snapshot is swapped for original files (decision D11).

NeuroMorpho serves two versions of every reconstruction:

- The **original** file is the lab's final reconstruction. Metrics computed from it match the lab's table exactly.
- The **standardized** file is NeuroMorpho's processed copy. It flips two axes, re-centers the file on a soma center about 2 µm from the lab's, and rounds some coordinates. The root is still at the origin, but every dendrite point sits about 2 µm differently relative to it. For most neurons the counts are unchanged and lengths and distances shift by under 1% from the lab's values. But NeuroMorpho's file is not always the same reconstruction as the one behind the lab's table: for 101 of the 2,465 snapshot neurons (80 in the cohort) at least one count differs, 105 differ in total length by more than 1%, and 6 by more than 5%. The count differences are concentrated in `TME07-1` (63 neurons) and absent from `TME08-1` and `TME09-1`.

The snapshot uses standardized files because NeuroMorpho suspended programmatic access to original files in November 2026. Original files can still be downloaded by hand, one neuron at a time. Once v1 has shipped and a script can fetch them again, from NeuroMorpho or from BIL, the snapshot is swapped for original files (decision D11).

The script follows NeuroMorpho's rules for programmatic access:

- Metadata and measurements come from the API. Files come from their direct URLs, which NeuroMorpho's FAQ defines as `/dableFiles/yang_xw/CNG version/{neuron name}.CNG.swc`.
- It never requests a `.jsp` page. NeuroMorpho forbids scripted access to those pages and blocks clients that do it.
- Every request sends a User-Agent that names Dendrometer and gives a contact address.
- Requests run one at a time, with a delay between them.

The manifest, `data/manifest.csv`, is committed. It records the source URL, fetch date, and SHA-256 of every snapshot file and every reference table. The first fetch writes it, and every later fetch is checked against it. The checksum detects later changes but not a bad first download; Tier 2 covers that, because a damaged file won't reproduce its reference values.

**Reference tables.** The lab's CSVs and the paper's workbooks live in `data/reference/`, which is gitignored. They aren't committed because the lab's repo has no license and the paper isn't open access. The fetch script downloads the lab's CSVs from `github.com/UCLA-Yang/Dendritome_analysis` at commit `cfec151c55f96f8f5adac1ded199f2509427631d`, and the two workbooks v1 needs (`MOESM4` and `MOESM13`) from the paper's Source Data links. If the publisher refuses a scripted download, the two workbooks are saved into the same folder by hand, and the script still checks them against the manifest.

The paper's workbook lists 68 more P56 reconstructions that aren't in the lab's table, including every neuron from section 01A of `TME07-1`. They have no labels or reference values, so the snapshot leaves them out.

Everything downstream reads only the snapshot and the reference tables. Tests never touch the network. Tests that need the full snapshot or the reference tables (the join and cohort counts, the full Tier 2 run, and Tier 4) run on Cal's machine and are skipped when the data is absent, as it is in CI. CI runs everything else on synthetic trees and a small committed fixture set. The fixtures are about 20 standardized files, each with its NeuroMorpho measurements: 18 cohort neurons chosen by a fixed rule (the smallest, median, and largest total length for each type in each subregion), plus neurons 154 and 318. The fixtures also hold the original files for 154 and 318 and the lab's eight values for those two. Neuron 318 is a surface neuron outside the cohort. It is kept because its original file was checked by hand against the lab's table, and that check doesn't depend on cohort membership. The full snapshot is gitignored. The fixture files are committed unmodified, with the license and citations in §3.1.

This design exists because remote archives are unreliable: BIL was offline for more than three weeks in November 2026 during a data-center migration. A pinned snapshot makes that kind of outage irrelevant to development and testing.

### 3.3 Joining sources

Neuron identifiers are formatted differently across sources:

```text
lab table:    154_TME07-1_30x_Str_01B_xyz-3898-10758-110
NeuroMorpho:  154_07-1_30x_01B_xyz-3898-10758-110
BIL file:     154_TME07-1_30x_Str_01B_x3898_y10758_z110.swc
```

All three encode the same fields, so the join key is `(index, brain, section, x, y, z)`, parsed from any form. The parser is unit-tested on all three formats.

- **Lab table to NeuroMorpho.** The NeuroMorpho name is the lab's ID with `TME` and `_Str` removed. Phase 0 checked this against NeuroMorpho's listing of the archive: it holds for every lab neuron except 1192 (§3.2).
- **Lab table to the workbook.** All 2,466 lab neurons match exactly one workbook entry, and 68 workbook entries match nothing (§3.2). A test asserts both counts.

Any neuron that fails to join is listed in a report, never silently dropped.

### 3.4 Analysis cohort

The cohort is P56 caudoputamen neurons with surface neurons excluded, built with the lab's documented filters from its published tables (decision D3):

1. Start from the 2,466 P56 neurons.
2. Keep neurons registered to CP (`Striatal.Subregion` is CPr, CPi, or CPc): 2,248 neurons.
3. Keep non-surface neurons (`standardized_z >= 0.3`): **1,871 neurons (1,017 D1, 854 D2; 279 CPr, 951 CPi, 641 CPc)**.

The comparison in step 3 must be `>=`: four CP neurons have a value of exactly 0.3.

A test asserts every one of these counts exactly. If any count differs, the cohort is wrong and nothing downstream runs.

The snapshot holds 1,870 of the cohort's neurons, because neuron 1192 is left out (§3.2): 1,017 D1 and 853 D2; 279 CPr, 951 CPi, and 640 CPc.

### 3.5 File format

Both versions of the two neurons checked look like this. The loader's run over the full snapshot in Week 1 confirms it for every file.

- Coordinates in micrometers, with the soma root at the origin.
- A three-point soma: the root, plus two more type-1 points attached to it.
- Every other point is type 3 (dendrite). There is no axon.
- One root, IDs numbered from 1 in order, parents listed before children, and no multifurcations.
- Original files start with a comment header of lines beginning with `#`. It names the lab's source file, which matches the BIL filename. Standardized files have no header.

The loader assumes none of this. It skips comment lines and reports each problem as an issue. A **fatal** issue makes the file unusable: `morphology` is `None`, and an upload returns 422. A **warning** is reported and the file is still measured.

| Issue | Severity |
|---|---|
| No root, or more than one | Fatal |
| A row that can't be parsed, a repeated ID, a parent ID that doesn't exist, or a point not connected to the root | Fatal |
| No dendrite points | Fatal |
| Unsorted or non-contiguous IDs | Warning; the loader re-indexes |
| Zero or negative radii | Warning; no v1 metric uses radius |
| Type codes other than 1 (soma) and 3 (dendrite) | Warning |
| Multifurcations | Warning (§4) |
| Two points at the same coordinates | Warning |

Points of other types are kept in the `Morphology` but not measured: every metric counts type-3 points only.

## 4. Metrics

All lengths are in micrometers, and the SWC coordinates need no scaling. Conventions follow L-Measure wherever a reference value exists (decision D4), since the lab's feature names match L-Measure's.

| Metric | Definition | Lab table column | NeuroMorpho field |
|---|---|---|---|
| `total_length` | Sum of segment lengths over all dendrite points, including the segment from the soma root to each stem's first point | `Length` | `length` |
| `n_stems` | Number of dendrite points whose parent is a soma point | `N_stems` | `n_stems` |
| `n_bifurcations` | Number of dendrite points with two or more children | `N_bifs` | `n_bifs` |
| `n_tips` | Number of dendrite points with no children | `N_tips` | none |
| `n_branches` | Number of branches (§2) | `N_branch` | `n_branch` |
| `max_branch_order` | Highest branch order in the tree, with stems at order 0 | `Branch_Order` | `branch_Order` |
| `max_path_distance` | Largest path distance from the soma root to any dendrite point | `Max_PathDistance` | `pathDistance` |
| `max_euclidean_distance` | Largest straight-line distance from the soma root to any dendrite point | `Max_EucDistance` | `eucDistance` |
| `sholl_profile` | Crossings at radii `step, 2·step, …`; default step 10 µm | none (Tier 3) | none |

**Conventions**

These reproduce both sets of reference values on the neurons checked (§5): the lab's values from original files, and NeuroMorpho's from a standardized file.

- **Soma:** points with SWC type 1. The root is the soma center, and every distance is measured from it. The two other soma points are children of the root. In two snapshot files (neurons 1059 and 1185 of `TME10-3`) one of them has dendrites attached. Those dendrites are stems, and their path distance runs along the tree from the root through that soma point, which matches NeuroMorpho's value for 1185. Every metric counts dendrite points only, so soma points never count as stems or tips.
- **Stem segments:** total length and path distance include the segment from the soma root to each stem's first point. Leaving it out makes total length about 5% short of the reference.
- **Branch order:** stems are order 0, and the reference value is the per-neuron maximum. The reference table requires the starting point: 64 neurons have more bifurcations than a count starting at 1 would allow.
- **Multifurcations:** a dendrite point with three or more children is reported as a warning and treated as one branch point. It adds one to `n_bifurcations`, each child starts a new branch, and each child's branch order is one more than its parent's. The reference trees have none (the tip identity in §5 holds for all 2,466 neurons), so this rule has no reference value behind it. The two count identities in §5 hold only for trees without multifurcations.
- **Sholl crossing:** a segment crosses the sphere of radius `r` when one endpoint's distance from the soma root is less than `r` and the other's is greater than or equal to `r`.

**Contracts**

```python
@dataclass(frozen=True)
class Morphology:
    neuron_id: str
    xyz: np.ndarray           # (n, 3) float, µm
    radius: np.ndarray        # (n,)  float, µm
    types: np.ndarray         # (n,)  int, SWC type codes
    parent_index: np.ndarray  # (n,)  int, row index of parent; -1 for root

@dataclass(frozen=True)
class Issue:
    code: str                 # e.g. "MULTIPLE_ROOTS"
    detail: str

@dataclass(frozen=True)
class LoadResult:
    path: Path
    morphology: Morphology | None   # None when the file is unusable
    issues: list[Issue]

def load_swc(path: Path) -> LoadResult: ...
def compute_metrics(m: Morphology) -> Metrics: ...
def sholl_profile(m: Morphology, step_um: float = 10.0) -> ShollProfile: ...
```

`parent_index` stores row positions rather than SWC IDs, so every computation after loading is independent of how IDs were numbered.

## 5. Validation

**Tier 1 — Synthetic trees (unit tests).** Hand-built trees with answers computed by hand: a single stem, a Y, an asymmetric tree, a long chain, a trifurcation, a three-point soma, and a file with unsorted IDs. Property-based tests on randomly generated binary trees check identities that must always hold:

- `n_tips == n_bifurcations + n_stems`
- `n_branches == 2 * n_bifurcations + n_stems`
- `max_path_distance >= max_euclidean_distance`

All three identities hold for all 2,466 rows of the lab's table.

**Tier 2 — Reference values.** Compute metrics for every snapshot neuron and compare them against two references.

- **NeuroMorpho's measurements,** which were computed from the same standardized files. Counts must match exactly. Lengths and distances must agree within 0.01% relative difference. NeuroMorpho publishes no tip count, so `n_tips` is judged only on the original-file fixtures.
- **The lab's table,** which was computed from the original files. Nothing is judged against it while the snapshot holds standardized files, because the differences are in the files and not the metrics (§3.2). The report gives, for each count, the share of neurons that match the lab's value, and for each length and distance, the median and largest difference.
- **Original-file fixtures.** For the original files in the fixture set, all eight metrics must match the lab's table: counts exactly, and lengths and distances within 0.01%.
- The output is a report with the per-metric pass rate against each reference and a list of mismatches.
- **Pass:** at least 99% of neurons within tolerance for each metric against NeuroMorpho's measurements, and every original-file fixture matching the lab's table. The report lists every mismatch against NeuroMorpho, and the ones inside the remaining 1% don't have to be explained.

Checks by hand before the build, on neurons 154 and 318 of `TME07-1`:

- From the original files, all eight metrics match the lab's table: the counts exactly, and the lengths and distances to six significant figures.
- From the standardized files, the counts match the lab's table exactly, and the lengths and distances are within 0.7%.
- From the standardized file of neuron 154, the seven metrics NeuroMorpho publishes match its values to the two decimal places it shows.

After the snapshot is swapped for original files (decision D11), counts, lengths and distances are judged against the lab's table (counts exactly, the rest at 0.01%), and the comparison with NeuroMorpho's measurements is dropped.

**Tier 3 — Sholl geometry.** Synthetic shapes with known answers:

- A straight stem crosses each sphere it reaches exactly once.
- A star of `k` straight stems gives `k` crossings at every radius shorter than the stems.
- A bifurcation between two radii doubles the count beyond it.

**Tier 4 — Analysis reproduction.** Two steps, so a failure points to a single cause:

- **4a, the statistics code.** Run Dendrometer's statistics on the lab's own feature values, which checks them independently of Dendrometer's metrics. The method is a one-way ANOVA of each feature by type (D1 or D2), with Bonferroni correction over 31 features (decision D7). It runs on the 1,871-neuron cohort: overall, within each of the three subregions, and within each of the 11 communities.

  Every F statistic, p-value, and adjusted p-value must match the paper's Fig. 3f source data to three significant figures, the precision of the smallest published p-values. That is 1,395 published values. Overall, 20 of 31 features are significant at adjusted p < 0.05.

  A check by hand before the build reproduced all 1,395 values. They do not reproduce on the 2,248 CP neurons, which independently confirms the cohort in §3.4.

  The percent change reported for each feature is `(mean D2 − mean D1) / mean D1 × 100`. The paper publishes it only in the figure, so it has no numeric check.
- **4b, end to end.** Run the same analysis on Dendrometer's eight computed metrics, for the 1,870 cohort neurons in the snapshot (§3.4). It keeps the Bonferroni factor of 31, so its adjusted p-values are comparable with 4a's. It is judged on the overall comparison: direction and significance must agree with 4a for each metric, with the one exception noted under the table. Results within subregions and communities are reported, not judged.

On the lab's values, the cohort gives these results for the metrics Dendrometer computes. The significance column matches the published values. Tier 4b must reproduce the direction and significance of each. NeuroMorpho's files may shift the percent changes slightly, for counts as well as lengths and distances, because 80 cohort neurons differ from the lab's reconstruction in at least one count (§3.2):

| Metric | D2 vs. D1 | Significant |
|---|---|---|
| `max_euclidean_distance` | −8.4% | Yes |
| `max_path_distance` | −6.7% | Yes |
| `total_length` | −6.0% | Yes |
| `n_stems` | −5.1% | Yes |
| `max_branch_order` | +3.5% | No (adjusted p = 0.052) |
| `n_bifurcations` | +1.0% | No |
| `n_branches` | +0.4% | No |
| `n_tips` | −0.1% | No |

`max_branch_order` sits close to the threshold, so a change in its significance is reported but isn't a failure.

## 6. Architecture

```text
fetch ─► snapshot ─► load + validate ─► Morphology ─► metrics ─► analysis
                                             │                       │
                                             └──── API ─► viewer ◄───┘
```

**Rules**

- `schema.py` holds the data types and imports nothing else from the project. Everything else depends on it.
- The core (`swc.py`, `metrics.py`, `sholl.py`) is pure: no network access, and no writes.
- Side effects live only at the edges: fetching, writing results, and serving HTTP.
- Inside batch processing, problems are values (`Issue`s), and one bad file never stops a run. At the boundaries, problems raise: a checksum mismatch fails the fetch, and an unusable uploaded file returns HTTP 422.

**Repo layout**

```text
dendrometer/
├── src/dendrometer/
│   ├── schema.py          data types only
│   ├── swc.py             parse + validate → LoadResult
│   ├── metrics.py         core metrics
│   ├── sholl.py           Sholl profile
│   ├── reference.py       join + compare against both references
│   ├── analysis.py        D1 vs. D2 statistics
│   └── cli.py             `dendrometer run`
├── api/                   FastAPI app
├── viewer/                React + Plotly
├── scripts/fetch_snapshot.py
├── data/                  manifest.csv and fixtures (committed); snapshot and reference (gitignored)
├── results/               written by `dendrometer run` (gitignored)
├── tests/
├── docs/                  SPEC.md, SPEC_CHANGELOG.md
├── CLAUDE.md              how to work in this repo
└── LATER.md               one-line notes for after v1
```

**Stack:** Python 3.14 with uv, NumPy, SciPy, pandas (reference tables only), pytest with Hypothesis, FastAPI, React with Plotly.js, Docker, GitHub Actions.

**Deployment:** one Docker image holds the API, the built viewer, the snapshot, and the results. The release image is built on Cal's machine after fetch and run. CI builds the same Dockerfile without the data, to check that it builds. Any host that runs one container will do, and it is picked in Week 3.

## 7. Interfaces

**Library:** the functions in §4, plus `compute_all(swc_dir)`, which measures every SWC file in a folder (for the snapshot, `data/snapshot/swc`) and returns a metrics table and an issue report.

**Command line:** `uv run dendrometer run` regenerates everything from the snapshot and the reference tables and writes it to `results/`: the metrics table, the issue report, the Tier 2 report, and the Tier 4 results. The API reads only `data/snapshot/` and `results/`.

**HTTP API**

| Endpoint | Returns |
|---|---|
| `GET /health` | Service status |
| `GET /neurons` | Neurons with metrics; filter by `type`, `subregion`; paginated |
| `GET /neurons/{id}` | One neuron's metrics and issues |
| `GET /neurons/{id}/morphology` | Points and parent links for the viewer |
| `GET /neurons/{id}/sholl?step=10` | Sholl profile |
| `GET /validation` | Tier 2 and Tier 4 summaries |
| `POST /analyze` | Metrics and issues for an uploaded SWC file; 422 if unusable; size-limited |

**Viewer**

- Neuron browser filtered by type and subregion
- 3D view colored by branch order, with an optional Sholl-sphere overlay
- Metrics panel for the selected neuron
- D1 vs. D2 summary

## 8. Decisions

| ID | Decision | Why | Rules out |
|---|---|---|---|
| D1 | Pinned local snapshot | Remote outages; reproducibility; offline tests | Live queries at run time |
| D2 | Analysis is D1 vs. D2 at P56 | Largest labeled cohort; published comparison; reference values available | HD comparison in v1 (stretch only) |
| D3 | Build the cohort with the lab's documented filters, verified by exact counts | Reproduction needs an identical cohort, and the lab publishes both the filters and their inputs | Our own exclusion rule or threshold |
| D4 | Follow L-Measure conventions where a reference exists | Tier 2 compares against L-Measure-named features | Conventions that can't be validated |
| D5 | Precomputed results, no database | The data is static and the API is read-only | Postgres, migrations |
| D6 | Plotly in React for the viewer | 3D lines and hover with little code | three.js, unless Plotly performance fails |
| D7 | Match the paper's published statistics: one-way ANOVA by type, Bonferroni over 31 features | Results are only comparable under the same test and correction, and this method reproduces the published Fig. 3f values | Choosing a different test for v1 |
| D8 | Name and package: `dendrometer` | Available on PyPI; no collision in neuroscience tooling | — |
| D9 | The snapshot holds the neurons in the lab's table, except neuron 1192 | Only these have labels and reference values, and neither of NeuroMorpho's two files for 1192 matches the lab's row | The 68 other P56 reconstructions in the paper's workbook; standing in one of NeuroMorpho's two files for 1192 |
| D10 | Build the snapshot from NeuroMorpho.Org's standardized files | BIL was offline for more than three weeks in November 2026 with no return date, and NeuroMorpho has suspended programmatic access to original files. Standardized files can be fetched within NeuroMorpho's rules, and its measurements give them an exact reference | Waiting on BIL; collecting 2,466 original files by hand |
| D11 | After v1 ships, swap the snapshot for original files once a script can fetch them, from NeuroMorpho or BIL | Original files are the lab's own geometry and match its table exactly | Treating standardized files as the permanent source |

## 9. Phases

A phase is done when its exit criteria pass. Anything else noticed along the way gets one line in `LATER.md` and is left for after v1, unless it would make a result wrong or stop the build.

**Phase 0 — Data (1–2 days)**

- NeuroMorpho's archive checked for all 2,466 neurons, with any missing ones listed.
- Snapshot fetched under the access rules in §3.2: standardized files and NeuroMorpho's measurements.
- Reference tables fetched into `data/reference/` and recorded in the manifest (§3.2).
- Original files downloaded by hand for the fixtures that include them.
- Join and cohort count tests written.
- *Exit:* manifest and fixtures committed; join and cohort count tests green on Cal's machine; every cohort neuron except 1192 present in the snapshot (§3.2). If any other cohort neuron is missing from NeuroMorpho, the spec is revised before Week 1 starts. A missing neuron outside the cohort is listed in the join report and left out.

**Week 1 — Core**

- Schema, loader with issue reporting, metrics, Sholl.
- Tiers 1 and 3 green.
- Loader and Tier 2 run on the full snapshot. The loader's issue report confirms the format in §3.5.
- *Exit:* Tier 2 passes (§5); CI green.

**Week 2 — Analysis and API**

- Tier 4 reproduction.
- Precomputed results.
- API with tests.
- *Exit:* Tier 4 passes; API integration tests green; Docker image builds.

**Week 3 — Viewer and release**

- Viewer, deployment, README covering purpose, data citation, validation results, and how to reproduce.
- *Exit:* live link; README reports Tier 2 and Tier 4 results; a fresh clone reproduces them with `uv sync`, `uv run python scripts/fetch_snapshot.py`, and `uv run dendrometer run`.

## 10. Cut lines

If time runs short, drop in this order:

1. `POST /analyze` (upload)
2. The D1 vs. D2 summary in the viewer (the API still serves it)
3. The Sholl-sphere overlay in the viewer (the API still serves Sholl)

Never cut: Tiers 1 and 2, the snapshot, CI, or the README's results.

**Stretch, only if ahead of schedule, in this order:**

1. The subregion comparisons from the paper's Extended Data Fig. 3: a Welch two-sample t-test of each feature for CPr vs. CPi, CPr vs. CPc, and CPi vs. CPc, overall and within each brain. Each feature is first divided by its per-brain median, as the lab's script does. A check by hand reproduced all 1,674 published values on the cohort from the lab's table. Two details the test needs: each published statistic has the sign of the second-named region minus the first, and the workbook's brains `P56#1` to `P56#5` are `TME07-1`, `TME08-1`, `TME09-1`, `TME10-1`, and `TME10-3`.
2. The HD (Q140) vs. wild-type comparison at 12 months, using the lab's 12-month table limited to CP (1,168 neurons) and the same two-step Tier 4. The workbook lists 1,299 12-month files from four wild-type and three Q140 brains. Their filenames follow a different pattern (`hTME15-1_Str_01_xyz-11296-3574-265_Final.swc`), so this join needs its own parser, and Phase 0 would need to confirm NeuroMorpho holds the 12-month files.

## 11. Future

- v2: EM-derived MICrONS skeletons, measuring how proofreading status changes morphology metrics.
- More of the lab's 31 features.
- A learned tracing model, scored by v2's comparison.
- A PyPI release.
