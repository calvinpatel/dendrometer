// The eight metrics as the panel shows them: a label, a formatted value, and a unit where there is one.

import type { Neuron } from './api.ts'

export interface MetricRow {
  label: string
  value: string
}

export const micrometers = (value: number) => `${value.toLocaleString('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} µm`
export const count = (value: number) => value.toLocaleString('en-US')

/** What each metric is called on the page, keyed by its name in the API. In the spec's order (SPEC §4). */
export const METRIC_LABELS: Record<string, string> = {
  total_length: 'Total length',
  n_stems: 'Stems',
  n_bifurcations: 'Bifurcations',
  n_tips: 'Tips',
  n_branches: 'Branches',
  max_branch_order: 'Max branch order',
  max_path_distance: 'Max path distance',
  max_euclidean_distance: 'Max straight-line distance',
}

/** One row per metric, in the spec's order. */
export function metricRows(neuron: Neuron): MetricRow[] {
  return [
    { label: METRIC_LABELS.total_length, value: micrometers(neuron.total_length) },
    { label: METRIC_LABELS.n_stems, value: count(neuron.n_stems) },
    { label: METRIC_LABELS.n_bifurcations, value: count(neuron.n_bifurcations) },
    { label: METRIC_LABELS.n_tips, value: count(neuron.n_tips) },
    { label: METRIC_LABELS.n_branches, value: count(neuron.n_branches) },
    { label: METRIC_LABELS.max_branch_order, value: count(neuron.max_branch_order) },
    { label: METRIC_LABELS.max_path_distance, value: micrometers(neuron.max_path_distance) },
    { label: METRIC_LABELS.max_euclidean_distance, value: micrometers(neuron.max_euclidean_distance) },
  ]
}