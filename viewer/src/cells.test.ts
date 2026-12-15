import { describe, expect, it } from 'vitest'
import type { Cell, CellDetail, CellPage, MetricDifferences, MetricValues } from './api.ts'
import {
  CELL_PAGE_SIZE,
  FIRST_CELL_PAGE,
  cellMetricRows,
  cellRangeLabel,
  formatDifference,
  hasNextCells,
  hasPreviousCells,
  lengthDifference,
  lengthRows,
  netChangeNote,
  nextCellPage,
  previousCellPage,
  rootNote,
  signedMicrometers,
  strategyLabel,
  unmeasuredNote,
  withCellFilter,
} from './cells.ts'

function metrics(total_length: number, n_tips: number): MetricValues {
  return {
    total_length, n_stems: 5, n_bifurcations: 30, n_tips, n_branches: 65,
    max_branch_order: 7, max_path_distance: 612.34, max_euclidean_distance: 401.06,
  } // prettier-ignore
}

const NO_DIFFERENCE: MetricDifferences = {
  total_length: 0, n_stems: 0, n_bifurcations: 0, n_tips: 0, n_branches: 0,
  max_branch_order: 0, max_path_distance: 0, max_euclidean_distance: 0,
} // prettier-ignore

// Nucleus 588839, a fixture cell: its dendrites grew between the releases and its axon did not change.
const CELL: Cell = {
  nucleus_id: 588839,
  status: 'ok',
  root_id_v117: '864691135358985048',
  root_id_v1926: '864691136210344892',
  same_id: false,
  strategy_dendrite: 'dendrite_extended',
  strategy_axon: 'axon_interareal',
  has_morphology: true,
  points: { v117: 8737, v1926: 8805 },
  metrics: {
    v117: { dendrite: metrics(5588.845, 39), axon: metrics(12154.3, 43) },
    v1926: { dendrite: metrics(5756.239, 39), axon: metrics(12154.3, 43) },
  },
  differences: {
    dendrite: { ...NO_DIFFERENCE, total_length: -2.908, n_bifurcations: null },
    axon: NO_DIFFERENCE,
  },
}

const DETAIL: CellDetail = {
  ...CELL,
  added_um: { total: 186.165, dendrite: 186.165, axon: 0 },
  removed_um: { total: 16.893, dendrite: 16.893, axon: 0 },
  length_change_um: { net: 167.394, added_minus_removed: 169.271, gap: 1.877 },
  issues: { v117: [], v1926: [] },
  reason: null,
  error: null,
}

const FRAGMENT: CellDetail = {
  ...DETAIL,
  nucleus_id: 153534,
  status: 'not_measured',
  points: null, metrics: null, differences: null,
  added_um: null, removed_um: null, length_change_um: null, issues: null,
  reason: 'the v117 skeleton has no soma point',
} // prettier-ignore

/** A page as the API would send it: `count` cells starting at `offset`, out of `total`. */
function pageOf(count: number, offset: number, total: number): CellPage {
  const cells = Array.from({ length: count }, (_, i) => ({ ...CELL, nucleus_id: offset + i }))
  return { total, limit: CELL_PAGE_SIZE, offset, cells }
}

describe('strategyLabel', () => {
  it('drops the compartment and reads as words', () => {
    expect(strategyLabel('dendrite_extended')).toBe('Extended')
    expect(strategyLabel('dendrite_clean')).toBe('Clean')
    expect(strategyLabel('axon_partially_extended')).toBe('Partially extended')
    expect(strategyLabel('axon_interareal')).toBe('Interareal')
    expect(strategyLabel('none')).toBe('None')
  })
})

describe('withCellFilter', () => {
  it('opens on the first page of the whole cohort, with no filter on', () => {
    expect(FIRST_CELL_PAGE).toEqual({ limit: CELL_PAGE_SIZE, offset: 0 })
  })

  it('adds a filter and keeps the others', () => {
    const clean = withCellFilter(FIRST_CELL_PAGE, { strategy_dendrite: 'dendrite_clean' })
    expect(clean).toEqual({ limit: CELL_PAGE_SIZE, offset: 0, strategy_dendrite: 'dendrite_clean' })
    expect(withCellFilter(clean, { has_morphology: true })).toEqual({ ...clean, has_morphology: true })
  })

  it('goes back to the first page, because the old offset may be past the new total', () => {
    const deep = { ...FIRST_CELL_PAGE, offset: 40 * CELL_PAGE_SIZE }
    expect(withCellFilter(deep, { strategy_axon: 'axon_interareal' }).offset).toBe(0)
  })

  it('clears a filter when given undefined, and leaves the old query alone', () => {
    const before = { ...FIRST_CELL_PAGE, strategy_axon: 'none' as const, has_morphology: true }
    const after = withCellFilter(before, { has_morphology: undefined })
    expect(after.has_morphology).toBeUndefined()
    expect(after.strategy_axon).toBe('none')
    expect(before.has_morphology).toBe(true)
  })
})

describe('paging', () => {
  it('moves one page at a time and keeps the filters', () => {
    const drawable = withCellFilter(FIRST_CELL_PAGE, { has_morphology: true })
    const second = nextCellPage(drawable)
    expect(second).toEqual({ ...drawable, offset: CELL_PAGE_SIZE })
    expect(previousCellPage(second)).toEqual(drawable)
    expect(previousCellPage(drawable).offset).toBe(0) // never before the first page
  })

  it('knows the first and last pages', () => {
    expect(hasPreviousCells(pageOf(25, 0, 2167))).toBe(false)
    expect(hasNextCells(pageOf(25, 0, 2167))).toBe(true)
    expect(hasPreviousCells(pageOf(17, 2150, 2167))).toBe(true)
    expect(hasNextCells(pageOf(17, 2150, 2167))).toBe(false)
    expect(hasNextCells(pageOf(25, 0, 25))).toBe(false)
  })

  it('labels where a page sits', () => {
    expect(cellRangeLabel(pageOf(25, 25, 2167))).toBe('26–50 of 2,167')
    expect(cellRangeLabel(pageOf(17, 2150, 2167))).toBe('2,151–2,167 of 2,167')
    expect(cellRangeLabel(pageOf(0, 0, 0))).toBe('No cells match')
  })
})

describe('formatDifference', () => {
  it('is a signed percentage, or a dash where there is no difference to show', () => {
    expect(formatDifference(-2.908)).toBe('−2.9%')
    expect(formatDifference(810.2)).toBe('+810.2%')
    expect(formatDifference(0)).toBe('0.0%')
    expect(formatDifference(null)).toBe('—') // undefined in the spec's sense: v1926 is zero and v117 is not
    expect(formatDifference(undefined)).toBe('—') // a cell that was not measured
  })
})

describe('lengthDifference', () => {
  it("is the difference in one compartment's total length", () => {
    expect(lengthDifference(CELL, 'dendrite')).toBe('−2.9%')
    expect(lengthDifference(CELL, 'axon')).toBe('0.0%')
    expect(lengthDifference(FRAGMENT, 'dendrite')).toBe('—')
  })
})

describe('signedMicrometers', () => {
  it('says which way a length went', () => {
    expect(signedMicrometers(167.394)).toBe('+167.4 µm')
    expect(signedMicrometers(-8980.784)).toBe('−8,980.8 µm')
    expect(signedMicrometers(0)).toBe('0.0 µm')
    expect(signedMicrometers(-0.04)).toBe('0.0 µm') // rounds to zero, so no sign
  })
})

describe('cellMetricRows', () => {
  it('has one row for each of the eight metrics, in the spec order', () => {
    expect(cellMetricRows(CELL, 'dendrite').map((row) => row.label)).toEqual([
      'Total length', 'Stems', 'Bifurcations', 'Tips', 'Branches',
      'Max branch order', 'Max path distance', 'Max straight-line distance',
    ]) // prettier-ignore
  })

  it('shows both releases and the difference, lengths in µm and counts as whole numbers', () => {
    const [length, , bifurcations, tips, , , path] = cellMetricRows(CELL, 'dendrite')
    expect(length).toEqual({ metric: 'total_length', label: 'Total length', v117: '5,588.8 µm', v1926: '5,756.2 µm', difference: '−2.9%' })
    expect(tips).toEqual({ metric: 'n_tips', label: 'Tips', v117: '39', v1926: '39', difference: '0.0%' })
    expect(path.v1926).toBe('612.3 µm')
    expect(bifurcations.difference).toBe('—') // an undefined difference
  })

  it('reads the compartment it is asked for', () => {
    expect(cellMetricRows(CELL, 'axon')[0].v117).toBe('12,154.3 µm')
  })

  it('is empty for a cell that was not measured', () => {
    expect(cellMetricRows(FRAGMENT, 'dendrite')).toEqual([])
  })
})

describe('lengthRows', () => {
  it('has added and removed length, in total and by compartment', () => {
    expect(lengthRows(DETAIL)).toEqual([
      { label: 'Added', total: '186.2 µm', dendrite: '186.2 µm', axon: '0.0 µm' },
      { label: 'Removed', total: '16.9 µm', dendrite: '16.9 µm', axon: '0.0 µm' },
    ])
    expect(lengthRows(FRAGMENT)).toEqual([])
  })
})

describe('netChangeNote', () => {
  it('puts net change next to added minus removed, with the gap between them', () => {
    expect(netChangeNote(DETAIL)).toBe(
      'Net change in total length +167.4 µm. Added minus removed +169.3 µm, a gap of +1.9 µm.',
    )
    expect(netChangeNote(FRAGMENT)).toBeNull()
  })
})

describe('rootNote', () => {
  it('names both root ids, or says there is only one', () => {
    expect(rootNote(CELL)).toBe('Root id 864691135358985048 at v117 and 864691136210344892 at v1926.')
    const same = { ...CELL, same_id: true, root_id_v117: CELL.root_id_v1926 }
    expect(rootNote(same)).toBe('Root id 864691136210344892 at both releases.')
  })
})

describe('unmeasuredNote', () => {
  it('says why a cell has no numbers', () => {
    expect(unmeasuredNote(FRAGMENT)).toBe('Not measured: the v117 skeleton has no soma point.')
    const failed: CellDetail = { ...FRAGMENT, status: 'failed', reason: null, error: 'FileNotFoundError: no skeleton' }
    expect(unmeasuredNote(failed)).toBe('Failed: FileNotFoundError: no skeleton')
    expect(unmeasuredNote(DETAIL)).toBeNull()
  })
})
