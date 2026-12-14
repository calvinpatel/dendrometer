# Fixtures

A small set of real neuron reconstructions, committed so the tests have real files to run on when the full snapshot isn't present.

## What's here

- `standardized/`: 20 standardized SWC files from NeuroMorpho.Org, archive `Yang_XW`.
- `measurements/`: NeuroMorpho.Org's own measurements of the same 20 files, as its API returns them.
- `original/`: the original reconstruction files for neurons 154 and 318, downloaded by hand from NeuroMorpho.Org.
- `microns/`: twelve MICrONS skeletons for v2, with their own README, license and citation.
- `lab_values.csv`: eight published values for neurons 154 and 318, taken from the per-neuron table in the Yang Lab's analysis repository (`UCLA-Yang/Dendritome_analysis`). They are the reference for the exact check on the two original files.

The SWC and measurement files are unmodified copies.

## How the 20 were chosen

`scripts/make_fixtures.py` picks them:

- 18 neurons from the analysis cohort: for each type (D1, D2) in each subregion (CPr, CPi, CPc), the neurons with the smallest, median, and largest total length.
- Neurons 154 and 318, the two with original files. Neuron 318 is a surface neuron outside the cohort.

## License and citation

The reconstructions and measurements come from NeuroMorpho.Org and are licensed CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The same reconstructions are deposited at the Brain Image Library, also under CC BY 4.0.

If you use these files, cite:

1. Park CS, Yan M, Zhu M, et al. (2025). Dendritome mapping reveals the spatial organization of striatal neuron morphology. *Nature Neuroscience*. doi:10.1038/s41593-025-02085-z
2. NeuroMorpho.Org (RRID:SCR_002145).
3. Tecuatl C, Ljungquist B, Ascoli GA (2024). Accelerating the continuous community sharing of digital neuromorphology data. *FASEB BioAdvances* 6(7):207–221. doi:10.1096/fba.2024-00048
