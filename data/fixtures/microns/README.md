# MICrONS fixtures

Twelve neuron skeletons from the MICrONS cubic-millimetre dataset (`minnie65_public`), committed so the v2 tests have real cells to run on when the full skeleton cache isn't present.

## What's here

`skeletons/<root id>.npz` holds six cells, each as it stood at release 117 and at release 1926. They are the six cells of the reference table in `docs/SPEC_V2.md` §7.

| Nucleus id | Root id at release 117 | Root id at release 1926 |
|---|---|---|
| 269247 | 864691135584074360 | 864691135479404742 |
| 269485 | 864691135730415801 | 864691136195284556 |
| 324332 | 864691135431750898 | 864691135939998724 |
| 517898 | 864691135341159877 | 864691135686494647 |
| 588839 | 864691135358985048 | 864691136210344892 |
| 588983 | 864691135337845734 | 864691135572530981 |

## How the files differ from what MICrONS serves

Each file was converted from the reply of the MICrONS skeleton service (skeleton version 4) for one root id. It keeps five parts of the reply as NumPy arrays: `vertices` and `radius` in nanometres, `edges`, `compartment`, and `root`. The values are unchanged, and the rest of the reply is left out.

The files are copies of the ones `scripts/fetch_microns.py` caches. `scripts/make_microns_fixtures.py` copies them, and a test checks each against its checksum in `data/microns/manifest.csv`.

## License and citation

- Source: MICrONS Explorer, https://www.microns-explorer.org
- License: CC BY 4.0, https://creativecommons.org/licenses/by/4.0/ (provided without warranty, as the license states)
- Citation: The MICrONS Consortium et al. (2025). Functional connectomics spanning multiple areas of mouse visual cortex. *Nature* 640, 435–447. https://doi.org/10.1038/s41586-025-08790-w
