import { describe, expect, it } from 'vitest'
import type { CohortSummary, Compartment, GroupSummary, MetricName, Validation } from './api.ts'
import { axonNote, chartRows, headline, seriesOf, tableCell, tierLines, xFraction } from './cohort.ts'

function group(compartment: Compartment, strategy: string, metric: MetricName, n_cells: number, q1: number, median: number, q3: number): GroupSummary {
  return { compartment, strategy, metric, n_cells, n_undefined: 0, q1, median, q3, share_zero: 0, share_beyond_5: 0 }
}

// Total length and tips for four of the five real groups, with the cohort's own numbers. The API lists
// strategies in alphabetical order, which is not the order the page shows them in.
const GROUPS: GroupSummary[] = [
  group('dendrite', 'dendrite_clean', 'total_length', 234, -2.58, 0, 9.11),
  group('dendrite', 'dendrite_clean', 'n_tips', 234, 0, 10.58, 34.84),
  group('dendrite', 'dendrite_extended', 'total_length', 1924, -6.652, -0.848, 5.81),
  group('dendrite', 'dendrite_extended', 'n_tips', 1924, 0, 12.5, 38.95),
  group('axon', 'axon_fully_extended', 'total_length', 731, -96.37, -82.84, -52.78),
  group('axon', 'axon_fully_extended', 'n_tips', 731, -86.99, -50, 5.75),
  group('axon', 'axon_interareal', 'total_length', 110, 0, 0, 0),
  group('axon', 'axon_interareal', 'n_tips', 110, 0, 0, 0),
]

const SUMMARY: CohortSummary = {
  cells: { cohort: 2167, measured: 2158, not_measured: 9, failed: 0 },
  axon_left_out: { strategy_none: 41, no_axon_at_v1926: 37 },
  length_change_um: { added_median: 5362.854, removed_median: 565.849, gap_median_size: 2.46 },
  groups: GROUPS,
}

describe('xFraction', () => {
  it('runs from −100% at the left edge to +100% at the right, with zero in the middle', () => {
    expect(xFraction(-100)).toBe(0)
    expect(xFraction(0)).toBe(0.5)
    expect(xFraction(100)).toBe(1)
    expect(xFraction(-82.84)).toBeCloseTo(0.0858)
  })

  it('holds anything beyond the chart at its edge', () => {
    expect(xFraction(810.2)).toBe(1)
    expect(xFraction(-250)).toBe(0)
  })
})

describe('seriesOf', () => {
  it('lists a compartment\'s groups most thoroughly corrected first, with their cell counts', () => {
    expect(seriesOf(GROUPS, 'dendrite')).toEqual([
      { strategy: 'dendrite_extended', label: 'Extended', slot: 1, cells: 1924 },
      { strategy: 'dendrite_clean', label: 'Clean', slot: 2, cells: 234 },
    ])
  })

  it('keeps a strategy\'s slot when another strategy is missing, so a color always means the same thing', () => {
    // No partially extended group here: interareal stays in slot 3 and does not move up to 2.
    expect(seriesOf(GROUPS, 'axon').map((s) => [s.strategy, s.slot])).toEqual([
      ['axon_fully_extended', 1],
      ['axon_interareal', 3],
    ])
  })

  it('is empty when the summary has no groups', () => {
    expect(seriesOf([], 'axon')).toEqual([])
  })
})

describe('chartRows', () => {
  it('has one row for each of the eight metrics, in the spec order', () => {
    expect(chartRows(GROUPS).map((row) => row.label)).toEqual([
      'Total length', 'Stems', 'Bifurcations', 'Tips', 'Branches',
      'Max branch order', 'Max path distance', 'Max straight-line distance',
    ]) // prettier-ignore
  })

  it('places each group\'s quartiles and median across the chart, in the legend\'s order', () => {
    const [length] = chartRows(GROUPS)
    expect(length.dendrite.map((mark) => mark.strategy)).toEqual(['dendrite_extended', 'dendrite_clean'])
    const [fully, interareal] = length.axon
    expect(fully).toMatchObject({ strategy: 'axon_fully_extended', slot: 1, value: '−82.8%', range: '−96.4% to −52.8%', cells: '731 cells' })
    expect(fully.q1).toBeCloseTo(xFraction(-96.37))
    expect(fully.median).toBeCloseTo(xFraction(-82.84))
    expect(fully.q3).toBeCloseTo(xFraction(-52.78))
    // A group that did not change is a dot at zero: its line has no length.
    expect(interareal).toMatchObject({ slot: 3, q1: 0.5, median: 0.5, q3: 0.5, value: '0.0%' })
  })

  it('reads each metric from its own rows', () => {
    const tips = chartRows(GROUPS)[3]
    expect(tips.metric).toBe('n_tips')
    expect(tips.dendrite[0].value).toBe('+12.5%')
  })

  it('draws nothing for a metric with no groups, or for a group where no cell has a difference', () => {
    expect(chartRows(GROUPS)[1]).toMatchObject({ metric: 'n_stems', dendrite: [], axon: [] })
    const empty: GroupSummary = { ...GROUPS[0], n_cells: 0, median: null, q1: null, q3: null, share_zero: null, share_beyond_5: null }
    const [length] = chartRows([empty, GROUPS[2]])
    expect(length.dendrite.map((mark) => mark.strategy)).toEqual(['dendrite_extended'])
  })
})

describe('tableCell', () => {
  it('gives a group\'s median and its quartiles', () => {
    expect(tableCell(GROUPS, 'dendrite', 'dendrite_extended', 'total_length')).toEqual({ median: '−0.8%', range: '−6.7% to +5.8%' })
    expect(tableCell(GROUPS, 'axon', 'axon_fully_extended', 'n_tips')).toEqual({ median: '−50.0%', range: '−87.0% to +5.8%' })
  })

  it('is null where there is nothing to show', () => {
    expect(tableCell(GROUPS, 'axon', 'axon_partially_extended', 'total_length')).toBeNull()
    expect(tableCell(GROUPS, 'dendrite', 'dendrite_clean', 'n_stems')).toBeNull()
  })
})

describe('headline', () => {
  it('says how many cells were measured and how much length changed', () => {
    expect(headline(SUMMARY)).toBe(
      '2,158 of the 2,167 cohort cells are measured at both releases. ' +
        'Between v117 and v1926, a cell gained a median of 5,362.9 µm and lost a median of 565.8 µm.',
    )
  })

  it('stops after the count when nothing was measured', () => {
    const none: CohortSummary = {
      ...SUMMARY,
      cells: { cohort: 2, measured: 0, not_measured: 2, failed: 0 },
      length_change_um: { added_median: null, removed_median: null, gap_median_size: null },
    }
    expect(headline(none)).toBe('0 of the 2 cohort cells are measured at both releases.')
  })
})

describe('axonNote', () => {
  it('says who the axon groups leave out', () => {
    expect(axonNote(SUMMARY)).toBe('The axon groups leave out 41 cells with no axon strategy and 37 with no axon at v1926.')
    expect(axonNote({ ...SUMMARY, axon_left_out: { strategy_none: 0, no_axon_at_v1926: 0 } })).toBeNull()
  })
})

describe('tierLines', () => {
  const v1 = { passed: true, tier2: { passed: true, neurons: 20 }, tier4a: { passed: true, values: 1395 }, tier4b: { passed: true, neurons: 1870, overall: [] } }

  it('names the checks each tier ran', () => {
    const validation: Validation = {
      ...v1,
      tier5: { passed: true, checks: [
        { name: 'reference cell 588983 at v1926', status: 'passed', detail: '7,445 points' },
        { name: "converter against the service's own SWC", status: 'passed', detail: '20 of 20' },
      ] },
      tier6: { passed: false, checks: [{ name: 'reference table', status: 'failed', detail: '11 of 12 rows match' }] },
      tier7: { passed: true, checks: [
        { name: 'same-id cells have no difference', status: 'skipped', detail: 'needs the full cohort' },
        { name: 'nucleus 269247 has no difference and no change', status: 'passed', detail: 'two root ids' },
      ] },
    } // prettier-ignore
    expect(tierLines(validation)).toEqual([
      { name: 'Tier 5', passed: true, detail: "reference cell 588983 at v1926; converter against the service's own SWC" },
      { name: 'Tier 6', passed: false, detail: 'reference table' },
      { name: 'Tier 7', passed: true, detail: 'nucleus 269247 has no difference and no change (1 skipped: they need the full cohort)' },
    ])
  })

  it('is empty where the server has no MICrONS results', () => {
    expect(tierLines(v1)).toEqual([])
  })

  it('says so when every check of a tier was skipped', () => {
    const validation: Validation = { ...v1, tier5: { passed: true, checks: [{ name: 'a', status: 'skipped', detail: '' }] } }
    expect(tierLines(validation)).toEqual([{ name: 'Tier 5', passed: true, detail: 'no check ran here (1 skipped: they need the full cohort)' }])
  })
})
