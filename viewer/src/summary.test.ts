import { describe, expect, it } from 'vitest'
import type { MetricComparison } from './api.ts'
import { formatP, formatPercent, summaryRows } from './summary.ts'

function comparison(metric: string, ours: number, lab: number, oursP: number, labP: number): MetricComparison {
  return {
    metric,
    ours: { percent_change: ours, p_adjusted: oursP, significant: oursP < 0.05 },
    lab: { percent_change: lab, p_adjusted: labP, significant: labP < 0.05 },
    same_direction: Math.sign(ours) === Math.sign(lab),
    same_significance: oursP < 0.05 === labP < 0.05,
  }
}

// Three of the eight Week 2 results, in the order the API sends them.
const OVERALL = [
  comparison('total_length', -6.0156, -6.0069, 0.000234, 0.0002446),
  comparison('max_branch_order', 3.41, 3.52, 0.071, 0.052),
  comparison('max_euclidean_distance', -8.42, -8.4, 1e-9, 2e-9),
]

describe('formatPercent', () => {
  it('shows one decimal place and always a sign', () => {
    expect(formatPercent(-6.0156)).toBe('−6.0%')
    expect(formatPercent(3.41)).toBe('+3.4%')
    expect(formatPercent(-8.449)).toBe('−8.4%')
  })

  it('uses a real minus sign, not a hyphen', () => {
    expect(formatPercent(-1)).toBe('\u22121.0%')
  })

  it('shows a change that rounds to zero without a sign', () => {
    expect(formatPercent(-0.04)).toBe('0.0%')
    expect(formatPercent(0.04)).toBe('0.0%')
    expect(formatPercent(0)).toBe('0.0%')
  })
})

describe('formatP', () => {
  it('keeps two significant figures', () => {
    expect(formatP(0.0081234)).toBe('0.0081')
    expect(formatP(0.0709)).toBe('0.071')
    expect(formatP(0.000234)).toBe('0.00023')
    expect(formatP(0.5)).toBe('0.5')
    expect(formatP(1)).toBe('1')
  })

  it('stops at "< 0.0001" for very small values', () => {
    expect(formatP(0.00009999)).toBe('< 0.0001')
    expect(formatP(1e-12)).toBe('< 0.0001')
    expect(formatP(0.0001)).toBe('0.0001')
  })
})

describe('summaryRows', () => {
  it('orders the metrics from the largest decrease to the largest increase', () => {
    expect(summaryRows(OVERALL).map((row) => row.metric)).toEqual(['max_euclidean_distance', 'total_length', 'max_branch_order'])
  })

  it('leaves the list it was given in its original order', () => {
    summaryRows(OVERALL)
    expect(OVERALL[0].metric).toBe('total_length')
  })

  it('uses the same metric names as the metrics panel', () => {
    expect(summaryRows(OVERALL).map((row) => row.label)).toEqual(['Max straight-line distance', 'Total length', 'Max branch order'])
    expect(summaryRows([comparison('something_new', 1, 1, 1, 1)])[0].label).toBe('something_new')
  })

  it('formats both sides of each comparison', () => {
    const length = summaryRows(OVERALL)[1]
    expect([length.ours, length.lab, length.oursP, length.labP]).toEqual(['−6.0%', '−6.0%', '0.00023', '0.00024'])
  })

  it('scales each bar against the largest change in the table', () => {
    const bars = summaryRows(OVERALL).map((row) => row.bar)
    expect(bars[0]).toBe(-1) // the largest change fills its half
    expect(bars[1]).toBeCloseTo(-6.0156 / 8.42)
    expect(bars[2]).toBeCloseTo(3.41 / 8.42)
  })

  it('says whether the change is significant, and names the lab when the two analyses differ', () => {
    const [distance, length, order] = summaryRows(OVERALL)
    expect([distance.significant, length.significant, order.significant]).toEqual(['Yes', 'Yes', 'No'])

    const split = summaryRows([comparison('n_stems', -4.9, -5.1, 0.06, 0.0042)])[0]
    expect(split.significant).toBe('No (lab: Yes)')
  })

  it('copes with an empty list and with no change at all', () => {
    expect(summaryRows([])).toEqual([])
    expect(summaryRows([comparison('n_tips', 0, 0, 1, 1)])[0].bar).toBe(0)
  })
})