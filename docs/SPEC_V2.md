# Dendrometer v2 — Spec

Last changed 2026-12-15 · Changes: [`SPEC_V2_CHANGELOG.md`](./SPEC_V2_CHANGELOG.md) · Builds on [`SPEC.md`](./SPEC.md) (v1)

---

## 0. Summary

v2 points Dendrometer at neurons reconstructed from electron microscopy in the MICrONS cubic-millimetre dataset. Those reconstructions are corrected by hand over time, and each public release freezes every cell as it stood that day. v2 takes the same cell at the first public release (v117, June 2021) and at v1926 (September 2026), measures both, and reports how far the earlier measurements were from the later ones.

- **Status:** baseline for the build. It changes only when the build proves it wrong. Each change is made in place, with one line in the changelog.
- **Owner and authorship:** as v1.
- **Timebox:** two weeks from the start of Phase 1, plus a short data phase before it (§10).
- **v1 stays as it is.** Everything in `SPEC.md` still holds. v2 adds to it, and v1's tests must keep passing without being edited.

## 1. Scope

**v2 goals**

1. Build the list of hand-corrected cells and find each one's v117 version by nucleus id (§3.2).
2. Download both skeletons of every cell once, into a local cache (§3.3).
3. Turn a MICrONS skeleton into Dendrometer's `Morphology` (§4).
4. Compute the v1 metrics separately for dendrites and for the axon (§5).
5. Compare the two versions of each cell and summarize the differences by how the cell was corrected (§6).
6. Serve the comparison through the API and a new viewer page, on the existing deployment.
7. Make the result reproducible from a fresh clone with three commands, given a free MICrONS access token.

**Non-goals for v2**

- Image, segmentation or mesh data. v2 reads skeletons and tables only.
- Synapses and connectivity.
- Treating v1926 as the true shape of a cell. It is the reference, not the truth (§12).
- Apical versus basal dendrites. MICrONS labels every dendrite point as type 3.
- Statistical tests. The comparison is descriptive.
- Cells whose v117 version was several cells joined together. They are counted, not measured (§3.2).
- Machine learning.

## 2. Glossary

New terms only. v1's glossary still applies.

- **MICrONS:** a public electron-microscopy dataset of about one cubic millimetre of mouse visual cortex. Its public data is called `minnie65_public`.
- **Proofreading:** correcting a cell's reconstruction by hand.
- **Merge error:** a piece of another cell wrongly attached. **Split error:** a piece of the cell wrongly missing.
- **Clean:** every merge error removed; missing pieces may remain. **Extended:** merge and split errors both fixed, with branch ends followed out.
- **Version:** a frozen public copy of the dataset, named by a number. v2 uses 117 and 1926.
- **Root id:** the id of one reconstructed object in one state. Every edit gives the object a new root id.
- **Nucleus id:** the id of a detected cell nucleus. It never changes, so it identifies a cell across versions.
- **Skeleton:** a cell reduced to points joined by edges. MICrONS serves one per root id.
- **Compartment:** the part of the cell a point belongs to, in SWC type codes: 1 soma, 2 axon, 3 dendrite.
- **Token:** the personal key MICrONS issues for its data service.

## 3. Data

### 3.1 Sources

| Source | Contents | Used for |
|---|---|---|
| Table `proofreading_status_and_strategy`, v1926 | One row per hand-corrected cell: its root id, and how its dendrites and axon were corrected | Cohort; grouping |
| Table `nucleus_detection_v0`, v117 and v1926 | Every nucleus id and the root id under it at that version | Following a cell across versions; counting nuclei per root |
| MICrONS skeleton service | A skeleton for a root id | Input morphologies |

Access is through `caveclient`, with one client per version: `CAVEclient("minnie65_public", version=117)` and `version=1926`. The version is always given. A client without one silently uses the newest release.

### 3.2 Cohort

1. Start from the 2,345 rows of the proofreading table at v1926.
2. Keep cells whose v1926 root holds exactly one nucleus: **2,261**. That nucleus's id is the cell's nucleus id. The proofreading table's own `id` column is a row number. The 84 dropped hold no nucleus, and all have dendrite strategy `none`.
3. Look up each cell's root at v117 by nucleus id. All 2,261 have one. 2,193 have a different root id from v1926, and 68 have the same one.
4. Keep cells whose v117 root also holds exactly one nucleus: **2,167 cells (2,099 with a changed id, 68 with the same id)**. The 94 dropped sat in a v117 root holding two or more nuclei. One of those roots held 1,740.

A test asserts every count above. If any differs, nothing downstream runs.

Step 4 assumes the 68 same-id cells hold one nucleus at v117, as they do at v1926. They are the same object, so they should. The test confirms it.

Among the 2,261 cells of step 2:

| Dendrite strategy | Cells | | Axon strategy | Cells |
|---|---|---|---|---|
| `dendrite_extended` | 2,022 | | `axon_partially_extended` | 1,343 |
| `dendrite_clean` | 239 | | `axon_fully_extended` | 757 |
| | | | `axon_interareal` | 120 |
| | | | `none` | 41 |

Among the 2,167 cohort cells:

| Dendrite strategy | Cells | | Axon strategy | Cells |
|---|---|---|---|---|
| `dendrite_extended` | 1,932 | | `axon_partially_extended` | 1,266 |
| `dendrite_clean` | 235 | | `axon_fully_extended` | 740 |
| | | | `axon_interareal` | 120 |
| | | | `none` | 41 |

The count test asserts both tables. The cohort needs 4,266 distinct skeletons: 2,167 at v1926 and 2,099 more at v117.

A cell with the same root id at both versions is kept. Its difference is zero on every metric, which is a real result.

Nine cohort cells have a v117 skeleton that is a single point with no soma (§3.4). They stay in `cohort.csv` and are counted, not measured, which leaves **2,158 measured cells**.

### 3.3 Cache

A fetch script builds the cohort table and downloads every skeleton once.

- `data/microns/cohort.csv` holds one row per cohort cell: nucleus id, both root ids, both strategies. Committed.
- `data/microns/skeletons/<root_id>.npz` holds one skeleton: vertices, edges, radius, compartment, root. Where the service sends no radius, the file holds NaN. Gitignored.
- `data/microns/manifest.csv` records each skeleton's root id, skeleton version, fetch date, and a checksum of its arrays. Committed. The first fetch writes it and later fetches are checked against it. A skeleton that differs from its manifest row is listed as a failure and not saved.
- `data/microns/failures.csv` lists every skeleton that could not be fetched or that differs from the manifest, with the reason. Committed.
- `data/microns/tables/` holds the proofreading table at v1926 and the nucleus table at v117 and v1926, as fetched. Gitignored, and listed in the manifest. The cohort is built from these saved tables, and the count test reads them.
- `data/microns/service_swc/<root_id>.csv` holds the service's own SWC for the 20 Tier 5 cells. Gitignored, and listed in the manifest.

The fetch script builds `cohort.csv`. The count test works the counts out again from the saved tables on its own and compares.

The skeleton service has its own version number for how skeletons are built. v2 uses skeleton version 4, named on every call. It is the default written into caveclient 8.3.0, so the checks on 2026-12-11 used it too. Each reply states its skeleton version, and the fetch refuses a reply that states another.

Downloads run four at a time. A cell that fails is recorded and the run continues. A rerun fetches only what is missing.

The token stays on Cal's machine. It is never in the repo, in CI, or in the image. Everything after the fetch reads only the cache, and tests never touch the network.

### 3.4 Skeleton format

Surveyed across all 4,266 cached skeletons in Phase 0.

- `vertices` is an (N, 3) array in nanometres. `radius` is per point, in nanometres. One skeleton was served without a radius (§3.3).
- `edges` is an (E, 2) array of row numbers. There are no ids and no parent column.
- `compartment` is per point: 1, 2 or 3. No other code appears.
- Every skeleton is one tree: one piece, with one edge fewer than it has points.
- `root` is the row of the single soma point, and it is always the last row. The exception is nine v117 skeletons, each a single dendrite-coded point with no soma and no edges.
- Rows are not in parent-before-child order, and the order of the two ends of an edge is not guaranteed.
- A skeleton has at most one axon stem. It leaves the soma in most cells and a dendrite in the rest (1,636 and 464 at v1926). No skeleton has a dendrite point under an axon point.
- Many skeletons have no axon points: 1,016 at v117 and 67 at v1926. Everything in them that is not the soma is coded dendrite (§5).
- Almost every skeleton has a point with three or more children. The soma has a median of 8.

### 3.5 Terms of use

Read on 2026-12-11. MICrONS Explorer's terms release the site's material under CC BY 4.0, which allows copying and sharing it, changed or unchanged, with attribution. The terms shown when a token is issued are the same page. The citation policy asks for the MICrONS Consortium paper (*Nature*, 2025) and, on a website, a visible citation and a link to www.microns-explorer.org wherever the data is shown.

So skeleton files may be committed as fixtures and may ship in the public image. The fixtures folder, the README and the Proofreading page each carry the license, the citation and the link, and say that the skeletons were converted from the service's output.

## 4. Conversion

```python
def skeleton_to_morphology(sk: dict, neuron_id: str) -> tuple[Morphology, list[Issue]]: ...
def write_swc(m: Morphology, path: Path) -> None: ...
```

- Walk outward from the soma point over the edges, treating them as undirected. Each point's parent is the point it was reached from. The soma's parent is -1.
- Rows are reordered into that walk, so the soma is first and every parent comes before its children.
- Coordinates and radius are divided by 1,000 to give micrometres. Coordinates stay in the dataset's frame and are not re-centred, so the two versions of a cell line up.
- Types are the compartment codes.
- If the walk does not reach every point, the skeleton is in more than one piece. That raises `ValueError` with the number reached and the total. A piece is never dropped silently.
- If the root is not a soma point, there is nothing to measure from. That raises `ValueError` too.
- The issues returned are warnings, and the cell is still measured: `MULTIFURCATION`, as in v1, and `DENDRITE_UNDER_AXON`. Each is reported once per cell, with a count.

## 5. Metrics by compartment

```python
def compute_metrics(m: Morphology, compartment: int = 3) -> Metrics: ...
```

The eight v1 metrics are computed for one compartment at a time. The default is dendrite, which is v1's behaviour.

For compartment `c`:

- Only points of type `c` are counted.
- A point's children are its children of type `c`. An axon leaving a dendrite is therefore not a dendrite branch point.
- A **tip** is a point of type `c` with no children of type `c`, even when another compartment continues from it.
- A **stem** is a point of type `c` whose parent is not of type `c`. For a dendrite that parent is normally the soma, as in v1. For an axon it is the soma or a dendrite point.
- A segment belongs to the compartment of its child point. Total length includes the segment that joins a stem to its parent.
- Path and straight-line distances are measured from the soma root, as in v1. A path may run through points of another compartment.
- A compartment with no points gives zero for all eight metrics.

On v1's files this gives exactly v1's numbers, because those files hold only soma and dendrite points.

A dendrite point whose parent is an axon point is reported as a warning. It is still measured, as a dendrite stem.

The Sholl profile stays dendrite-only and is not part of the comparison.

**Labels at v117.** A v1926 skeleton is measured with its own compartment codes. A v117 skeleton is measured with v1926's codes carried over to it:

```python
def carry_labels(old: Morphology, new: Morphology, distance_um: float = 0.5) -> Morphology: ...
```

- A v117 point with a v1926 point of the same cell within the matching distance (§6) takes that point's code.
- Any other v117 point takes the code of the nearest such point on its way to the soma. A wrongly attached piece therefore counts toward the compartment it hung from.
- The soma code is never carried. A v117 point that would take it, because it hung straight from the soma or sits within the matching distance of the v1926 soma point, is coded dendrite. Pieces hanging straight from the soma are in 547 of the 2,158 measured cells, with a median of 14 µm.

The service's own v117 codes are not used for the comparison. It gives no axon codes for 1,016 of the v117 skeletons and codes everything in them as dendrite, so "dendrite at v117" would mean a different thing in half the cells. Where the service codes both versions (1,146 cells), its v117 codes agree with the carried ones at 99.50% of matched points.

## 6. Comparison

For each measured cell and each compartment, v2 holds the eight metrics at v117 and at v1926. The v117 skeleton is measured with carried labels (§5).

- **Difference:** `(v117 − v1926) / v1926 × 100`. Negative means the v117 cell had less. When both values are zero the difference is zero. When only the v1926 value is zero the difference is undefined; it is skipped and counted.
- **Added length:** a v1926 point is new if no v117 point of the same cell lies within the matching distance. Added length is the sum of the segments whose child point is new.
- **Removed length:** the same in reverse. A v117 point is gone if no v1926 point lies within the matching distance.

The matching distance is 0.5 µm. Matching ignores compartment. Added and removed length are reported per compartment, by the child point's code: v1926's own for added length, the carried code for removed length.

Net change alone can hide what happened: one checked axon doubled in length while losing 35 tips. Added and removed length separate the two. Removed length is mostly merge errors taken out, and added length is mostly split errors filled in.

For each cell the report also gives added minus removed next to the net change in total length. They should be close. The gap is reported, not judged.

**Summaries.** Dendrite metrics are grouped by dendrite strategy. Axon metrics are grouped by axon strategy, leaving out cells with axon strategy `none` and cells with no axon points at v1926. There are 67 of the latter, and 37 of them have another strategy, so they would show as a false zero. For each metric and group: the number of cells, the median difference, the quartiles, the share of cells at zero (a difference smaller than 1e-6 % in size), and the share more than 5% away from zero.

**Same object check.** Both skeletons of a cell are rooted at the same nucleus position, so the distance between the two soma points is zero for every cell and shows nothing. The check is the skeleton itself. A v117 skeleton with no soma point is a fragment, and its cell is not measured (§3.2). Phase 0 found nine, all single points. Nothing sits between them and whole skeletons: the next smallest v117 skeleton has 204 points and a soma.

## 7. Validation

Tier numbers continue from v1.

**Tier 5 — Conversion.**

- Hand-built skeletons with known answers: soma not in the first row; edges written child-first, parent-first, and mixed; rows out of order. All give the same metrics.
- A two-piece skeleton raises `ValueError`.
- Nanometres in, micrometres out.
- On Cal's machine: for 20 cohort cells at v1926, total length from this converter matches total length from the SWC the service itself returns, within 1e-9 relative difference. The 20 are evenly spaced through the cohort sorted by nucleus id.
- Reference cell, nucleus 588983 at v1926: 7,445 points, soma at row 7444, compartment counts 1 / 3,962 / 3,482, total length 14,846.251 µm.

**Tier 6 — Metrics by compartment.**

- Hand-built trees with known answers: an axon leaving the soma; an axon leaving the middle of a dendrite; an axon leaving the last point of a dendrite; a dendrite under an axon; a cell with no axon points.
- Property tests on random trees with random compartment labels. Within each compartment, when no point has more than two children of that compartment:
  - `n_tips == n_bifurcations + n_stems`
  - `n_branches == 2 * n_bifurcations + n_stems`
- When the soma is a single point: dendrite total length plus axon total length equals the sum of all segments.
- Carried labels, on hand-built whole, merged and cut versions of one cell with every v117 point coded dendrite: a kept point takes v1926's code, and a wrongly attached piece takes the code of the branch it hangs from, or dendrite when it hangs from the soma.
- On Cal's machine: over the cells the service codes at both versions, the carried codes match the service's v117 codes at 99.5% of matched points, within 0.1 of a percentage point.
- All v1 tests pass unedited. On Cal's machine, `dendrometer run` writes the same v1 metrics table as before the change.
- The reference table below. Lengths must match within 0.1 µm. Tip counts must match exactly.

Checked by hand on 2026-12-11, with a throwaway script that measured straight from the edges and used none of Dendrometer's code:

| Nucleus | Version | Root id | Points | Dendrite µm | Dendrite tips | Axon µm | Axon tips |
|---|---|---|---|---|---|---|---|
| 588983 | 117 | 864691135337845734 | 7,389 | 7126.2 | 64 | 7603.0 | 33 |
| 588983 | 1926 | 864691135572530981 | 7,445 | 7243.2 | 65 | 7603.0 | 33 |
| 517898 | 117 | 864691135341159877 | 1,534 | 3269.2 | 53 | 0.0 | 0 |
| 517898 | 1926 | 864691135686494647 | 5,044 | 4350.4 | 55 | 6360.1 | 46 |
| 324332 | 117 | 864691135431750898 | 9,138 | 2735.6 | 33 | 14975.8 | 245 |
| 324332 | 1926 | 864691135939998724 | 17,080 | 3667.9 | 35 | 30283.7 | 210 |
| 269485 | 117 | 864691135730415801 | 11,458 | 2912.8 | 30 | 20045.7 | 195 |
| 269485 | 1926 | 864691136195284556 | 11,653 | 3075.1 | 31 | 20342.7 | 197 |
| 269247 | 117 | 864691135584074360 | 4,738 | 2858.1 | 16 | 6824.2 | 53 |
| 269247 | 1926 | 864691135479404742 | 4,738 | 2858.1 | 16 | 6824.2 | 53 |
| 588839 | 117 | 864691135358985048 | 8,737 | 5588.8 | 39 | 12154.3 | 43 |
| 588839 | 1926 | 864691136210344892 | 8,805 | 5756.2 | 39 | 12154.3 | 43 |

Three more checked cells have the same root id at both versions: nuclei 581967, 582056 and 559081.

These values are at skeleton version 4. Phase 0 reproduced all twelve rows with that version named. The v117 rows use the service's own codes, because this table tests the metrics. The comparison uses carried labels (§5).

**Tier 7 — Comparison.**

- Hand-built whole, merged and cut versions of one cell, with known answers. Merged against whole gives removed length equal to the glued-on piece and no added length. Cut against whole gives the reverse.
- Every same-id cell has a difference of exactly zero on every metric.
- Nucleus 269247, which has two root ids and the same points, edges and compartments at both (only radius differs), has zero difference, zero added length and zero removed length.
- The cohort counts in §3.2. On Cal's machine: 2,158 cells measured and 9 not measured.

## 8. Architecture and interfaces

v1's rules hold: the core is pure, side effects live at the edges, and one bad cell never stops a run.

```text
fetch ─► cohort + skeleton cache ─► skeleton_to_morphology ─► metrics (dendrite, axon) ─► compare ─► API ─► viewer
```

**New and changed files**

```text
src/dendrometer/
├── skeleton.py      skeleton → Morphology; write SWC (pure)
├── metrics.py       gains the compartment argument
├── compare.py       two versions of a cell → carried labels, differences; group summaries (pure)
├── microns.py       per-cell run: read cache, write results
└── cli.py           gains `dendrometer microns`
scripts/fetch_microns.py    cohort table and skeleton cache; the only file that imports caveclient
scripts/fetch_microns.py.lock   the fetch script's own lockfile
data/microns/               cohort.csv, manifest.csv and failures.csv (committed); skeletons/, tables/ and service_swc/ (gitignored)
results/microns/            written by `dendrometer microns` (gitignored)
```

**Per-cell run**

- One function per cell, `run_cell(cell, fetch)`, where `cell` is the cell's row of `cohort.csv`. `fetch` is passed in, so tests run on hand-built cells and the real run reads the cache.
- One result file per cell, with status `ok`, `not_measured` or `failed`. A cell whose v117 skeleton has no soma point is `not_measured`. A failed cell writes its error into its own file and the run carries on. Every run recomputes every cell from the cache. Only the fetch skips what it already has.
- Result files are written to a temporary name and then renamed, so a crash never leaves a half-written file that looks finished.

**Dependencies.** `scripts/fetch_microns.py` declares its own dependencies in an inline script header (`caveclient==8.3.0` and `cloud-volume==12.16.2`) and runs in its own environment. caveclient needs cloud-volume to fetch a skeleton and does not install it itself. Its lockfile, `scripts/fetch_microns.py.lock`, is committed. The project's `pyproject.toml` and `uv.lock` do not change. The script imports nothing from `dendrometer`, and the core, the API and the image do not need `caveclient`.

**Command line.** `uv run dendrometer microns` rebuilds everything in `results/microns/` from the cache: per-cell results, the cohort table with differences, the group summaries, the Tier 5 to 7 report, and the skeletons of the cells the image shows. `dendrometer run` is unchanged.

**HTTP API**

| Endpoint | Returns |
|---|---|
| `GET /microns/cells` | Cohort cells with both versions' metrics and differences, and whether the cell's skeletons are in the image; filter by `strategy_dendrite`, `strategy_axon`, `has_morphology`; paginated |
| `GET /microns/cells/{nucleus_id}` | One cell: ids, strategies, metrics at both versions, differences, added and removed length, issues |
| `GET /microns/cells/{nucleus_id}/morphology?version=117` | Points, parents and compartments for the viewer, and whether each point has a match in the other version; 404 for a cell whose skeletons are not in the image |
| `GET /microns/summary` | Group summaries |
| `GET /validation` | Gains Tiers 5 to 7 |

Root ids are strings in result files and API responses, and are read as strings from `cohort.csv`. Nucleus ids are integers.

**Viewer.** A new Proofreading page:

- Cell browser filtered by strategy
- 3D view of both versions of a cell on top of each other, colored kept, added, removed
- Metrics at both versions for the selected cell
- Summary chart of differences by strategy

**Deployment.** The same image and host as v1. The image holds results for every cohort cell, and skeletons for about 100: the cohort sorted by dendrite total-length difference, taking evenly spaced cells, plus the six cells in §7. `dendrometer microns` copies them into `results/microns/skeletons/`. Both depend on §3.5.

## 9. Decisions

Numbering continues from v1.

| ID | Decision | Why | Rules out |
|---|---|---|---|
| D12 | Compare the same cell at two releases, v117 and v1926, followed by nucleus id | The service returned a skeleton for all six past v117 roots tried, and each cell acts as its own control | Comparing corrected cells against different, uncorrected cells |
| D13 | Call v117 "the first public release", not "uncorrected" | No proofreading table was found at v117, and some cells were unchanged since then | Claiming to measure correction from scratch |
| D14 | Cohort is cells with one nucleus under their root at both versions | A root holding several nuclei is several cells, and its skeleton has no single soma to measure from | Measuring the 94 cells joined to others at v117; the 84 without a single-nucleus root at v1926 |
| D15 | Measure dendrites and axon, with the same eight metrics, through one `compartment` argument that defaults to dendrite | On the cells checked, axons changed most and dendrite length was up to 25% short at v117; a default keeps v1 untouched | Dendrite-only v2; separate axon code |
| D16 | Differences are relative to v1926 | A v117 value can be zero (a cell with no axon yet); v1926 is the better-corrected state | Percent change from v117 |
| D17 | Skeletons are cached once with a pinned skeleton version and checksums; the token stays on Cal's machine | Same reasons as D1; CI and the image can't hold a personal token | Live queries at run time; a token in CI |
| D18 | `caveclient` and `cloud-volume` are dependencies of the fetch script only, declared in the script itself | caveclient needs pandas below 3 and the project needs pandas 3, and uv resolves a project's extras together with its own dependencies. Neither package is needed to compute or serve anything | A core that imports caveclient; an optional extra |
| D19 | The matching distance is 0.5 µm | Across the 2,158 measured cells, the gap between added minus removed and net change is small at any distance up to 0.5 µm (a median of 2.5 µm per cell at 0.5 µm) and grows beyond it. Exact matching has a slightly smaller gap, but it counts a point that shifted beside an edit as both removed and added, which raises removed length by a median of 4% per cell | Exact matching; larger distances, which miss the start of a new branch |
| D20 | v117 is measured with v1926's compartment codes, carried over by position | The service gives no axon codes for 1,016 v117 skeletons and codes everything in them as dendrite. With its codes, the 945 of those cells that have an axon at v1926 showed a median of 14% more dendrite at v117 than at v1926. Where it codes both versions, its v117 codes agree with the carried ones at 99.50% of matched points | Each version's own codes; comparing by compartment only where both versions are coded |
| D21 | A cell whose v117 skeleton has no soma point is counted, not measured | Nine v117 skeletons are a single point, with nothing to measure from | Reporting a fragment as a cell that was 100% short |

## 10. Phases

A phase is done when its exit criteria pass. Anything else noticed along the way gets one line in `LATER.md`, unless it would make a result wrong or stop the build.

**Phase 0 — Data and open checks (1–2 days)**

- Fetch script runs with its own dependencies; `scripts/fetch_microns.py.lock` committed; `pyproject.toml` and `uv.lock` unchanged; v1 tests still green.
- Terms of use read and §3.5 settled.
- Skeleton version pinned and recorded in §3.3.
- Cohort table built; count tests written.
- Skeletons fetched into the cache, with the manifest; failures listed.
- Format survey over the cache: compartment codes, points per skeleton, soma points per skeleton, pieces per skeleton, dendrite points under axon points, soma shift.
- The gap between added minus removed and net change, surveyed over the cache at 0.5 µm.
- *Exit:* count tests green on Cal's machine; both skeletons cached for at least 99% of cohort cells, with the rest listed; the survey agrees with §3.4, or the spec is revised before Phase 1; the §7 table reproduced on the pinned skeleton version, or replaced.

**Phase 1 — Core**

- `skeleton.py`, the `compartment` argument, carried labels, the per-cell run with safe writes.
- *Exit:* Tiers 5 and 6 pass; v1 tests pass unedited; CI green.

**Phase 2 — Comparison and release**

- `compare.py`, summaries, API endpoints with tests, the Proofreading page, README, deploy.
- *Exit:* Tier 7 passes; the live site shows the Proofreading page; the README reports the results and the limits in §12; a fresh clone with a token reproduces the results with `uv sync`, `uv run scripts/fetch_microns.py`, and `uv run dendrometer microns`.

## 11. Cut lines

If time runs short, drop in this order:

1. The report of added and removed length. Matching itself stays, because carried labels need it. The viewer then colors by version.
2. The 3D view on the Proofreading page. The API still serves morphologies.
3. The summary chart. The API still serves the summaries.

Never cut: Tiers 5 to 7, the cohort count tests, the cache and manifest, v1's tests staying green, or the limits in the README.

**Stretch, only if ahead of schedule, in this order:**

1. The releases in between (943, 1300, 1507, 1621, 1718, 1822) for the image's sample of cells, to show each cell's path over time.
2. The 94 cells joined to others at v117, reported as their own group.
3. Sholl profiles at both versions.

## 12. Limits the README must state

- v1926 is the reference, not the truth. Clean dendrites can still be missing pieces, and most axons are only partly followed out.
- v117 is the first public release, not an uncorrected state. Some cells were already corrected by then.
- The cohort is cells that MICrONS chose to correct. It is not a random sample of the dataset.
- Leaving out cells joined to others at v117 removes the worst starting points, so the differences reported are on the low side.
- Many axons leave the imaged volume, so axon metrics describe the reconstruction more than the whole cell.
- Compartment codes come from the skeleton service's v1926 skeletons and are carried over to v117 by position. A piece that was wrongly attached at v117 belongs to neither compartment of the cell. It is counted with the one it hung from, or as dendrite when it hung from the soma.
- Nine cells whose v117 skeleton is a single point are left out.
- Added and removed length depend on the matching distance, because points beside an edit can shift slightly. On the cells checked, moving it between an exact match and 2 µm changed them by tens of µm per cell, or by up to about 5% where the lengths were in the thousands. A small value is not evidence of an edit.
