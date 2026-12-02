import { describe, expect, it } from 'vitest'
import type { Neuron } from './api.ts'
import { metricRows } from './metrics.ts'

const NEURON: Neuron = {
  neuron_id: '0003_10-3_30x_02A_xyz-7174-11291-81',
  type: 'D2',
  subregion: 'CPr',
  community: 'CPr_m',
  in_cohort: true,
  total_length: 2602.4567,
  n_stems: 5,
  n_bifurcations: 22,
  n_tips: 27,
  n_branches: 49,
  max_branch_order: 5,
  max_path_distance: 201.04,
  max_euclidean_distance: 149.96,
}

describe('metricRows', () => {
  it('has one row for each of the eight metrics, in the spec order', () => {
    expect(metricRows(NEURON).map((row) => row.label)).toEqual([
      'Total length',
      'Stems',
      'Bifurcations',
      'Tips',
      'Branches',
      'Max branch order',
      'Max path distance',
      'Max straight-line distance',
    ])
  })

  it('shows lengths to one decimal place with their unit', () => {
    const rows = Object.fromEntries(metricRows(NEURON).map((row) => [row.label, row.value]))
    expect(rows['Total length']).toBe('2,602.5 µm')
    expect(rows['Max path distance']).toBe('201.0 µm')
    expect(rows['Max straight-line distance']).toBe('150.0 µm')
  })

  it('shows counts as whole numbers with no unit', () => {
    const rows = Object.fromEntries(metricRows(NEURON).map((row) => [row.label, row.value]))
    expect([rows['Stems'], rows['Bifurcations'], rows['Tips'], rows['Branches'], rows['Max branch order']]).toEqual([
      '5',
      '22',
      '27',
      '49',
      '5',
    ])
  })
})