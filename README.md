# Dendrometer

Dendrometer measures the shape of neurons from SWC reconstructions. It computes eight morphology metrics and a Sholl profile for each neuron, checks them against published reference values, and reproduces the comparison of D1 and D2 medium spiny neurons from Park et al., *Nature Neuroscience* (2025). The results are served by an HTTP API and shown in an interactive 3D viewer.

As an undergraduate I traced striatal neurons by hand in neuTube on the Yang Lab's Neuronal Reconstruction Team at UCLA, the team behind this dataset. Dendrometer picks up where that work ended: it measures the finished reconstructions and checks its numbers against the published ones.

**Live viewer:** https://dendrometer.calvinpatel.dev

![The Dendrometer viewer: the neuron list filtered to CPr, one D2 neuron's metrics, and its 3D reconstruction colored by branch order with Sholl spheres](docs/viewer.png)

## What's in it

- **A loader** that reads SWC files into a typed model and reports problems per file instead of crashing.
- **Eight metrics per neuron:** total length, stems, bifurcations, tips, branches, maximum branch order, maximum path distance, and maximum straight-line distance from the soma. Each neuron also gets a Sholl profile.
- **Validation** against two independent sets of reference values, and a reproduction of a published analysis.
- **An API and a viewer:** browse 2,465 neurons, rotate each one in 3D colored by branch order, overlay Sholl spheres, and read the D1 vs. D2 summary.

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

**Tests:** `uv run pytest`. They never touch the network. Tests that need the full snapshot skip when it is absent, as it is in CI. The rest run on hand-built trees and a small committed fixture set.

## Run the viewer

After the commands above, build and run the same image the live site runs. This needs Docker.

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
| `GET /validation` | Tier 2 and Tier 4 summaries |
| `POST /analyze` | Metrics and issues for an uploaded SWC file |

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

Dendrometer is not on PyPI. Run this inside the repository with `uv run python`.

## Layout

```text
src/dendrometer/   the library: schema, loader, metrics, Sholl, reference comparison, statistics, CLI
api/               FastAPI app
viewer/            React and Plotly viewer (TypeScript)
scripts/           fetch_snapshot.py, make_fixtures.py
data/              manifest.csv and fixtures (committed); snapshot and reference tables (fetched)
tests/             pytest and Hypothesis
docs/              SPEC.md and SPEC_CHANGELOG.md
```

[`docs/SPEC.md`](docs/SPEC.md) says what was built, how each metric is defined, and how it is validated. [`docs/SPEC_CHANGELOG.md`](docs/SPEC_CHANGELOG.md) lists what changed during the build and why.

## Limits

- The snapshot holds NeuroMorpho's standardized files, not the lab's original files. NeuroMorpho suspended scripted access to original files in November 2026. The plan is to swap them in once a script can fetch them again (SPEC decision D11).
- One cohort neuron, 1192, is left out. NeuroMorpho holds it as two reconstructions, and neither matches the lab's row.
- Dendrometer computes 8 of the 31 features in the lab's analysis.

## Data, licenses, and citations

- **Code:** MIT license. See [`LICENSE`](LICENSE).
- **Reconstructions and measurements:** from NeuroMorpho.Org, archive `Yang_XW`, licensed CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The same reconstructions are deposited at the Brain Image Library, also under CC BY 4.0. The SWC and measurement files in [`data/fixtures/`](data/fixtures/) are unmodified copies.
- **Reference tables:** the lab's tables (`UCLA-Yang/Dendritome_analysis`) and the paper's Source Data workbooks are not redistributed here. The fetch script downloads them from their sources.

If you use the data, cite:

1. Park CS, Yan M, Zhu M, et al. (2025). Dendritome mapping reveals the spatial organization of striatal neuron morphology. *Nature Neuroscience*. doi:10.1038/s41593-025-02085-z
2. NeuroMorpho.Org (RRID:SCR_002145).
3. Tecuatl C, Ljungquist B, Ascoli GA (2024). Accelerating the continuous community sharing of digital neuromorphology data. *FASEB BioAdvances* 6(7):207–221. doi:10.1096/fba.2024-00048
