// The eight metrics as the panel shows them: a label, a formatted value, and a unit where there is one.

import type { Neuron } from './api.ts'

export interface MetricRow {
  label: string
  value: string
}

const micrometers = (value: number) => `${value.toLocaleString('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} µm`
const count = (value: number) => value.toLocaleString('en-US')

/** One row per metric, in the spec's order (SPEC §4). */
export function metricRows(neuron: Neuron): MetricRow[] {
  return [
    { label: 'Total length', value: micrometers(neuron.total_length) },
    { label: 'Stems', value: count(neuron.n_stems) },
    { label: 'Bifurcations', value: count(neuron.n_bifurcations) },
    { label: 'Tips', value: count(neuron.n_tips) },
    { label: 'Branches', value: count(neuron.n_branches) },
    { label: 'Max branch order', value: count(neuron.max_branch_order) },
    { label: 'Max path distance', value: micrometers(neuron.max_path_distance) },
    { label: 'Max straight-line distance', value: micrometers(neuron.max_euclidean_distance) },
  ]
}