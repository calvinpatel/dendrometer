# Dendrometer

A Python toolkit that measures the shape of neurons from SWC reconstructions, validated against published reference values.

**Status:** in progress. The core library is built and validated; the analysis, API and viewer are next.

## Validation so far

Run on 2,465 medium spiny neuron reconstructions from Park et al., *Nature Neuroscience* (2025), as archived on NeuroMorpho.Org:

- All seven metrics that NeuroMorpho publishes match its values on every neuron: counts exactly, lengths and distances within 0.01%.
- All eight metrics match the lab's own table on the original reconstruction files checked.
- For 101 neurons, NeuroMorpho's file differs from the reconstruction behind the lab's table. The validation reports this instead of judging against it; see `docs/SPEC.md` §3.2.

## Data

Reconstructions and measurements come from NeuroMorpho.Org and are licensed CC BY 4.0. Citations are in `data/fixtures/README.md`.

## Design

`docs/SPEC.md` describes what is being built and how it is validated.