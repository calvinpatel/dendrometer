# Dendrometer

Dendrometer measures the shape of neurons from their reconstructions. It computes eight morphology metrics and a Sholl profile for each neuron, checks them against published reference values, and reproduces the comparison of D1 and D2 medium spiny neurons from Park et al., *Nature Neuroscience* (2025).

Version 2 turns the same metrics on neurons reconstructed from electron microscopy in the MICrONS dataset. It takes 2,158 hand-corrected cells at the dataset's first public release and at its latest, and measures how far each cell's first reconstruction was from its corrected one.

The results are served by an HTTP API and shown in an interactive 3D viewer.

As an undergraduate I traced striatal neurons by hand in neuTube on the Yang Lab's Neuronal Reconstruction Team at UCLA, the team behind this dataset. Dendrometer picks up where that work ended: it measures the finished reconstructions and checks its numbers against the published ones.

**Live viewer:** https://dendrometer.calvinpatel.dev

![The Dendrometer viewer: the neuron list filtered to CPr, one D2 neuron's metrics, and its 3D reconstruction colored by branch order with Sholl spheres](docs/viewer.png)

![The Proofreading page: the list of MICrONS cells, and one cell drawn at both releases as a single 3D shape, gray where the releases agree, blue where length was added and red where it was removed](docs/proofreading.png)

## What's in it

- **A loader** that reads SWC files into a typed model and reports problems per file instead of crashing.
- **Eight metrics per neuron:** total length, stems, bifurcations, tips, branches, maximum branch order, maximum path distance, and maximum straight-line distance from the soma. Each neuron also gets a Sholl profile.
- **Validation** against two independent sets of reference values, and a reproduction of a published analysis.
- **An API and a viewer:** browse 2,465 neurons, rotate each one in 3D colored by branch order, overlay Sholl spheres, and read the D1 vs. D2 summary.
- **Version 2, on MICrONS:** a converter from the dataset's skeletons, the same eight metrics for dendrites and axon separately, and a comparison of each cell at two public releases. The viewer's Proofreading page draws both releases of a cell as one shape, colored by what was kept, added and removed.

## Results

The data is 2,465 medium spiny neuron reconstructions from the mouse striatum, published by Park et al. (2025) and archived on NeuroMorpho.Org. Every number in this section is rebuilt by `uv run dendrometer run`.

### Metrics against reference values (Tier 2)

**Against NeuroMorpho.Org's measurements of the same files.** All seven metrics NeuroMorpho publishes match on all 2,465 neurons. Counts match exactly, and lengths and distances agree within 0.01%. NeuroMorpho publishes no tip count.

**Against the lab's own table, on original files.** For the two neurons whose original reconstruction files are in the fixture set, all eight metrics match the lab's table: counts exactly, lengths and distances within 0.01%.

**Loader.** No file in the snapshot raised an issue.

**Against the lab's table, on the snapshot's files.** This comparison is reported, not judged. The snapshot holds NeuroMorpho's standardized copy of each file, which is not always the same reconstruction as the one behind the lab's table. NeuroMorpho's own published counts show the same differences, so the gap is in the files and not in the metrics. See [`docs/SPEC.md`](docs/SPEC.md) §3.2.

| Count | Neurons with the lab's value |
|---|---|
| Stems | 97.40% |
| Bifurcations | 96.71% |
| Tips | 98.58% |
| Branches | 96.47% |
| Maximum branch order | 98.34% |

| Length or distance | Median difference | Largest difference |
|---|---|---|
| Total length | 0.080% | 46.5% |
| Maximum path distance | 0.384% | 81.3% |
| Maximum straight-line distance | 0.423% | 15.5% |

### D1 vs. D2 medium spiny neurons (Tier 4)

The method is the paper's: a one-way ANOVA of each feature by neuron type, with Bonferroni correction over the 31 features the paper tests. A difference is significant when its adjusted p-value is below 0.05. The cohort is the 1,871 caudoputamen neurons left after surface neurons are excluded, built with the lab's own filters.

**The statistics code, on the lab's values (Tier 4a).** All 1,395 published values reproduce to three significant figures. That is the F statistic, p-value, and adjusted p-value for 31 features in 15 groups: the whole cohort, 3 subregions, and 11 communities. Overall, 20 of the 31 features differ significantly.

**End to end, on Dendrometer's metrics (Tier 4b).** The same analysis runs on the eight metrics Dendrometer computes, for the 1,870 cohort neurons in the snapshot. Direction and significance agree with the lab's values for all eight. Significance also agrees inside every subregion and community.

| Metric | D2 vs. D1, lab's values | Adjusted p | D2 vs. D1, Dendrometer | Adjusted p | Significant |
|---|---|---|---|---|---|
| Maximum straight-line distance | −8.39% | 4.1e-39 | −8.43% | 4.1e-39 | Yes |
| Maximum path distance | −6.67% | 7.3e-23 | −6.74% | 3.3e-23 | Yes |
| Total length | −6.01% | 0.00024 | −6.02% | 0.00023 | Yes |
| Stems | −5.13% | 0.0042 | −4.92% | 0.0081 | Yes |
| Maximum branch order | +3.52% | 0.052 | +3.41% | 0.071 | No |
| Bifurcations | +1.05% | 1 | +0.92% | 1 | No |
| Branches | +0.42% | 1 | +0.32% | 1 | No |
| Tips | −0.10% | 1 | −0.17% | 1 | No |

In words: D2 neurons are smaller than D1 neurons. Their dendrites reach about 8% less far from the soma and are about 6% shorter in total, and they have about 5% fewer stems. The numbers of bifurcations, branches, and tips do not differ.

### The same cell at two public releases of MICrONS (Tiers 5 to 7)

MICrONS is a cubic millimetre of mouse visual cortex imaged by electron microscopy. Its neurons are reconstructed by software and then corrected by hand, and each public release freezes every cell as it stood that day. Dendrometer takes each hand-corrected cell at the first public release (v117, June 2021) and at v1926 (September 2026), measures both, and reports how far the first was from the second.

v1926 is the reference here, not the truth, and v117 is the first public release, not an uncorrected state. See [Limits](#limits). Every number in this section comes from what `uv run dendrometer microns` writes to `results/microns/`.

**The cohort.** MICrONS lists 2,345 hand-corrected cells at v1926. Of those, 2,167 are a single cell with a single nucleus at both releases, which is what following a cell from one release to the other needs. Nine of them are a single point at v117 and are counted, not measured. That leaves 2,158 measured cells. For 68 of them the reconstruction is the same object at both releases, so every difference is zero.

**How the two releases are compared.**

- Each skeleton is converted to the model v1 uses, and the eight metrics are computed for the dendrites and for the axon separately.
- A difference is `(v117 − v1926) / v1926 × 100`. A negative number means the cell had less at v117.
- The points of the two releases are matched by position, within 0.5 µm. Length at v1926 with no match at v117 is *added*, and length at v117 with no match at v1926 is *removed*.
- v117 is measured with v1926's dendrite and axon labels, carried over by position. The skeleton service labels no axon at all in 1,016 of the v117 skeletons, so its own labels would not mean the same thing at both releases.

**Total length, by how MICrONS corrected each cell.**

| Compartment | How it was corrected | Cells | Median difference | Quartiles | Unchanged | More than 5% off |
|---|---|---|---|---|---|---|
| Dendrites | Extended | 1,924 | −0.8% | −6.7% to +5.8% | 5.3% | 56.8% |
| Dendrites | Clean | 234 | 0.0% | −2.6% to +9.1% | 11.1% | 51.7% |
| Axon | Fully extended | 731 | −82.8% | −96.4% to −52.8% | 1.5% | 94.7% |
| Axon | Partially extended | 1,239 | −80.7% | −93.5% to −48.8% | 1.0% | 95.2% |
| Axon | Interareal | 110 | 0.0% | 0.0% to 0.0% | 81.8% | 9.1% |

"Unchanged" is the share of cells whose total length is the same at both releases. The axon rows leave out 41 cells with no axon strategy and 37 with no axon at v1926. The viewer's Proofreading page shows the same table for all eight metrics.

In words:

- **Most of the axon was missing at v117.** In the two largest axon groups the median cell had 81% and 83% less axon length than at v1926, and about 95% of cells were more than 5% off.
- **Interareal axons had already been corrected.** 82% of those cells have the same axon length at both releases.
- **Dendrite length was right on average and wrong cell by cell.** The median difference is under 1%, but more than half of the cells are over 5% off, in both directions: some were missing pieces, and some carried pieces they later lost.
- **Dendrite branch counts were too high.** The median extended cell had 12.5% more dendrite tips and 14.3% more bifurcations at v117. Of the 2,158 cells, 1,590 had more dendrite tips at v117, and every one of them has dendrite length at v117 that v1926 no longer has: a median of 7 extra tips on 247 µm. None of the 160 cells with nothing removed from their dendrites has more tips. So the extra branches sit on short pieces that were later taken off, which is what a piece of another cell attached by mistake looks like.
- **Per cell,** a median of 5,363 µm was added between the releases and 566 µm removed. Added minus removed agrees with the net change in total length to a median of 2.5 µm per cell.

**Validation.** Each tier also has hand-built skeletons with known answers and property tests on random trees. On real cells:

- **Conversion (Tier 5).** For 20 cells spread evenly through the cohort, total length from Dendrometer's converter equals total length from the SWC file the MICrONS service itself returns, to a relative difference of 2e-16. The reference cell, nucleus 588983, converts to the point counts and length recorded in the spec.
- **Metrics by compartment (Tier 6).** Twelve skeletons were measured before the build with a script that shares no code with Dendrometer. All 12 match: lengths within 0.1 µm and tip counts exactly. The carried labels agree with the service's own v117 labels at 99.50% of 4,103,926 matched points, over the 1,146 cells the service labels at both releases. All of v1's tests pass unedited.
- **Comparison (Tier 7).** All 68 cells that are the same object at both releases have a difference of exactly zero on every metric. Nucleus 269247, which has two ids and the same points at both, has zero difference, nothing added and nothing removed.

## Reproduce

You need [uv](https://docs.astral.sh/uv/) and git. uv installs Python 3.14 if you don't have it.

```bash
git clone https://github.com/calvinpatel/dendrometer.git
cd dendrometer
uv sync
uv run python scripts/fetch_snapshot.py
uv run dendrometer run
```

**`fetch_snapshot.py`** downloads each neuron's SWC file and NeuroMorpho's measurements of it. It also downloads four reference tables: two CSVs from the lab's repository at a pinned commit, and two Source Data workbooks from the paper.

- It makes about 4,900 requests, one per second, so it takes about an hour and a half.
- It can be stopped and started again. Files already on disk are skipped.
- Every file is checked against its SHA-256 in [`data/manifest.csv`](data/manifest.csv).
- If the publisher refuses a workbook, the script names the file to save by hand.

**`dendrometer run`** measures every neuron, runs the validation and the analysis, and writes `results/`. It prints:

```text
neurons   2465 measured, 0 with issues
Tier 2    passed
Tier 4a   passed
Tier 4b   passed
```

Its exit code is 0 only when every tier passes.

### The MICrONS comparison

This part needs a free MICrONS access token, saved on your machine. MICrONS' own page says how to get and save one: [CAVEclient Setup](https://tutorial.microns-explorer.org/quickstart_notebooks/01-caveclient-setup.html). The token stays on your machine. It is never in this repository, in CI, or in the image.

```bash
uv run scripts/fetch_microns.py
uv run dendrometer microns
```

**`fetch_microns.py`** builds the cohort table and downloads both skeletons of every cohort cell into `data/microns/`. Note that the command has no `python` in it: the script declares its own dependencies and runs in its own environment, so the project itself never depends on the MICrONS client.

- It downloads 4,266 skeletons, four at a time. A full run took 26 minutes.
- It can be stopped and started again. Skeletons already on disk are skipped.
- Every skeleton is checked against its SHA-256 in [`data/microns/manifest.csv`](data/microns/manifest.csv).
- Every call names the release, 117 or 1926, and skeleton version 4.

**`dendrometer microns`** measures every cohort cell at both releases, runs the validation, and writes `results/microns/`. It prints:

```text
cells     2167: 2158 measured, 9 not measured, 0 failed
length    dendrite_clean: 234 cells, median +0.0% (quartiles -2.6% to +9.1%)
length    dendrite_extended: 1924 cells, median -0.8% (quartiles -6.7% to +5.8%)
length    axon_fully_extended: 731 cells, median -82.8% (quartiles -96.4% to -52.8%)
length    axon_interareal: 110 cells, median +0.0% (quartiles +0.0% to +0.0%)
length    axon_partially_extended: 1239 cells, median -80.7% (quartiles -93.5% to -48.8%)
Tier 5    passed (2 checks)
Tier 6    passed (2 checks)
Tier 7    passed (3 checks)
```

Its exit code is 0 only when no cell failed and every tier passed.

### Tests

`uv run pytest`. The tests never touch the network. Tests that need the full snapshot or the full MICrONS cache skip when it is absent, as it is in CI. The rest run on hand-built trees and small committed fixture sets, which include both releases of six MICrONS cells.

## Run the viewer

After the commands above, build and run the same image the live site runs. This needs Docker. The image holds the results for every MICrONS cell and the skeletons of 106 of them, which are the cells the Proofreading page can draw.

```bash
docker build -t dendrometer .
docker run --rm -p 8000:8000 dendrometer
```

Then open http://localhost:8000. The API's own documentation is at http://localhost:8000/docs.

For development, run the API and the viewer's dev server in two terminals:

```bash
uv run uvicorn api.main:create_app --factory
cd viewer && npm install && npm run dev
```

The dev server prints its address, usually http://localhost:5173.

## API

| Endpoint | Returns |
|---|---|
| `GET /health` | Service status and the number of neurons |
| `GET /neurons` | Neurons with metrics; filter by `type` and `subregion`; paginated |
| `GET /neurons/{id}` | One neuron's metrics and issues |
| `GET /neurons/{id}/morphology` | Points, parent links, and branch order for the 3D view |
| `GET /neurons/{id}/sholl?step=10` | Sholl profile |
| `GET /validation` | Tier 2 and Tier 4 summaries, and Tiers 5 to 7 |
| `POST /analyze` | Metrics and issues for an uploaded SWC file |
| `GET /microns/cells` | MICrONS cells with both releases' metrics and their differences; filter by `strategy_dendrite`, `strategy_axon` and `has_morphology`; paginated |
| `GET /microns/cells/{nucleus_id}` | One cell: ids, metrics at both releases, differences, added and removed length, issues |
| `GET /microns/cells/{nucleus_id}/morphology?version=117` | One release of a cell for the 3D view: points, parent links, compartments, and whether each point has a match in the other release |
| `GET /microns/summary` | The differences summarized by how each cell was corrected |

## Use it as a library

```python
from pathlib import Path

from dendrometer.metrics import compute_metrics
from dendrometer.sholl import sholl_profile
from dendrometer.swc import load_swc

result = load_swc(Path("data/fixtures/standardized/154_07-1_30x_01B_xyz-3898-10758-110.CNG.swc"))
print(result.issues)                                            # [] for a clean file
print(compute_metrics(result.morphology))                       # the eight metrics
print(sholl_profile(result.morphology, step_um=25).crossings)   # crossings at 25, 50, 75 µm, ...
```

Two releases of a MICrONS cell, from the committed fixtures:

```python
import numpy as np

from dendrometer.compare import added_length, carry_labels, removed_length
from dendrometer.metrics import compute_metrics
from dendrometer.schema import AXON
from dendrometer.skeleton import skeleton_to_morphology

folder = "data/fixtures/microns/skeletons"   # nucleus 324332 at v117 and at v1926
old, _ = skeleton_to_morphology(np.load(f"{folder}/864691135431750898.npz"), "v117")
new, _ = skeleton_to_morphology(np.load(f"{folder}/864691135939998724.npz"), "v1926")

print(compute_metrics(new, AXON).total_length)                      # 30283.7 µm of axon at v1926
print(compute_metrics(carry_labels(old, new), AXON).total_length)   # 14975.8 µm at v117, with v1926's labels
print(added_length(old, new))                                       # 25226.3 µm added, mostly axon
print(removed_length(old, new))                                     # 8980.8 µm removed
```

Dendrometer is not on PyPI. Run these inside the repository with `uv run python`.

## Layout

```text
src/dendrometer/   the library: schema, loader, metrics, Sholl, reference comparison, statistics, CLI;
                   for MICrONS: skeleton conversion, the comparison of two releases, the per-cell run
api/               FastAPI app
viewer/            React and Plotly viewer (TypeScript)
scripts/           fetch_snapshot.py, fetch_microns.py, and the two scripts that made the fixtures
data/              manifests, the MICrONS cohort table and fixtures (committed); snapshot, reference tables and skeleton cache (fetched)
tests/             pytest and Hypothesis
docs/              the two specs and their changelogs
```

[`docs/SPEC.md`](docs/SPEC.md) says what version 1 built, how each metric is defined, and how it is validated. [`docs/SPEC_V2.md`](docs/SPEC_V2.md) does the same for the MICrONS comparison. Each has a changelog beside it that lists what changed during the build and why.

## Limits

- The snapshot holds NeuroMorpho's standardized files, not the lab's original files. NeuroMorpho suspended scripted access to original files in November 2026. The plan is to swap them in once a script can fetch them again (SPEC decision D11).
- One cohort neuron, 1192, is left out. NeuroMorpho holds it as two reconstructions, and neither matches the lab's row.
- Dendrometer computes 8 of the 31 features in the lab's analysis.

**The MICrONS comparison**

- v1926 is the reference, not the truth. Dendrites corrected as "clean" can still be missing pieces, and most axons are only partly followed out.
- v117 is the first public release, not an uncorrected state. Some cells were already corrected by then: 82% of the interareal axons did not change in length.
- The cohort is the cells MICrONS chose to correct. It is not a random sample of the dataset.
- Cells that were joined to other cells at v117 are left out, 94 of them. That removes the worst starting points, so the differences reported are on the low side.
- Nine cells whose v117 reconstruction is a single point are left out.
- Many axons leave the imaged volume, so axon metrics describe the reconstruction more than the whole cell.
- Dendrite and axon labels come from the skeleton service's v1926 skeletons and are carried over to v117 by position. A piece that was attached by mistake at v117 belongs to neither compartment of the cell. It is counted with the one it hung from, or as dendrite when it hung from the soma. Nucleus 309170 shows the effect: it lost 15,740 µm that the service labels axon at v117, and all of it counts as removed dendrite because of where it hung. In 84 cells the carried labels also put a dendrite point under an axon point, and each such point counts as one more dendrite stem.
- Added and removed length depend on the matching distance, because points beside an edit can shift slightly. On the cells checked, moving it between an exact match and 2 µm changed them by tens of µm per cell, or by up to about 5% where the lengths were in the thousands. A small value is not evidence of an edit.
- The counts of bifurcations and branches lean on version 1's rule for a point with three or more children, which no outside reference checks. Such points are common here: 88% of the v117 skeletons and 78% of the v1926 skeletons have at least one.

## Data, licenses, and citations

- **Code:** MIT license. See [`LICENSE`](LICENSE).
- **Reconstructions and measurements:** from NeuroMorpho.Org, archive `Yang_XW`, licensed CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The same reconstructions are deposited at the Brain Image Library, also under CC BY 4.0. The SWC and measurement files in [`data/fixtures/`](data/fixtures/) are unmodified copies.
- **Reference tables:** the lab's tables (`UCLA-Yang/Dendritome_analysis`) and the paper's Source Data workbooks are not redistributed here. The fetch script downloads them from their sources.
- **MICrONS skeletons and tables:** from MICrONS Explorer, https://www.microns-explorer.org, licensed CC BY 4.0. The skeletons in [`data/fixtures/microns/`](data/fixtures/microns/) and in the image were converted from the replies of the MICrONS skeleton service: they keep each skeleton's points, edges, radii, compartment labels and root, unchanged, and leave out the rest. [`data/fixtures/microns/README.md`](data/fixtures/microns/README.md) has the details.

If you use the data, cite:

1. Park CS, Yan M, Zhu M, et al. (2025). Dendritome mapping reveals the spatial organization of striatal neuron morphology. *Nature Neuroscience*. doi:10.1038/s41593-025-02085-z
2. NeuroMorpho.Org (RRID:SCR_002145).
3. Tecuatl C, Ljungquist B, Ascoli GA (2024). Accelerating the continuous community sharing of digital neuromorphology data. *FASEB BioAdvances* 6(7):207–221. doi:10.1096/fba.2024-00048

If you use the MICrONS results, cite:

4. The MICrONS Consortium et al. (2025). Functional connectomics spanning multiple areas of mouse visual cortex. *Nature* 640, 435–447. doi:10.1038/s41586-025-08790-w
