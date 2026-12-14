# MICrONS data in this folder

`cohort.csv` is built from two tables of the MICrONS cubic-millimetre dataset
(`minnie65_public`): `proofreading_status_and_strategy` at v1926 and
`nucleus_detection_v0` at v117 and v1926. It holds a subset of their rows and
columns, joined by nucleus id. `manifest.csv` lists the skeletons and tables
fetched from MICrONS, by root id, with checksums computed here.

- Source: MICrONS Explorer, https://www.microns-explorer.org
- License: CC BY 4.0, https://creativecommons.org/licenses/by/4.0/ (provided
  without warranty, as the license states)
- Citation: The MICrONS Consortium et al. (2025). Functional connectomics
  spanning multiple areas of mouse visual cortex. *Nature* 640, 435–447.
  https://doi.org/10.1038/s41586-025-08790-w

The skeleton files and the source tables are not in this repository, apart
from twelve skeletons kept as test fixtures in `data/fixtures/microns/`.
`scripts/fetch_microns.py` downloads them with a free MICrONS access token.