// The Proofreading page's rules: its filters and paging, and how a cell's numbers read on the page.
// They live apart from the components so they can be tested as plain functions.

import type { Cell, CellDetail, CellFilters, CellPage, Compartment, MetricName } from './api.ts'
import { METRIC_LABELS, count, micrometers } from './metrics.ts'
import { formatPercent } from './summary.ts'

export const CELL_PAGE_SIZE = 25

// The strategies in MICrONS' proofreading table (SPEC_V2 §3.2), most thorough first.
export const DENDRITE_STRATEGIES = ['dendrite_extended', 'dendrite_clean'] as const
export const AXON_STRATEGIES = ['axon_fully_extended', 'axon_partially_extended', 'axon_interareal', 'none'] as const

/** A strategy as the page shows it: "axon_partially_extended" reads "Partially extended". */
export function strategyLabel(strategy: string): string {
  const words = strategy.replace(/^(dendrite|axon)_/, '').replaceAll('_', ' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** What the browser asks for when it opens: no filters, first page. A filter is something the visitor turns on. */
export const FIRST_CELL_PAGE: CellFilters = { limit: CELL_PAGE_SIZE, offset: 0 }

type Filter = Pick<CellFilters, 'strategy_dendrite' | 'strategy_axon' | 'has_morphology'>

/** Change a filter. Always returns to the first page, because the old offset may be past the new total. */
export function withCellFilter(query: CellFilters, change: Filter): CellFilters {
  return { ...query, ...change, offset: 0 }
}

export function nextCellPage(query: CellFilters): CellFilters {
  return { ...query, offset: (query.offset ?? 0) + CELL_PAGE_SIZE }
}

export function previousCellPage(query: CellFilters): CellFilters {
  return { ...query, offset: Math.max(0, (query.offset ?? 0) - CELL_PAGE_SIZE) }
}

export function hasNextCells(page: CellPage): boolean {
  return page.offset + page.cells.length < page.total
}

export function hasPreviousCells(page: CellPage): boolean {
  return page.offset > 0
}

/** Where this page sits in the whole list, e.g. "2,151–2,167 of 2,167". */
export function cellRangeLabel(page: CellPage): string {
  if (page.cells.length === 0) return 'No cells match'
  const number = (value: number) => value.toLocaleString('en-US')
  return `${number(page.offset + 1)}–${number(page.offset + page.cells.length)} of ${number(page.total)}`
}

/** A difference as the page shows it: "−2.9%", or a dash where there is none to show. */
export function formatDifference(value: number | null | undefined): string {
  return value === null || value === undefined ? '—' : formatPercent(value)
}

/** How far v117's total length was from v1926's, for one compartment. A dash for a cell that was not measured. */
export function lengthDifference(cell: Cell, compartment: Compartment): string {
  return formatDifference(cell.differences?.[compartment].total_length)
}

/** A length that says which way it went: "+167.4 µm", "−60.0 µm", "0.0 µm". */
export function signedMicrometers(value: number): string {
  const rounded = Math.round(value * 10) / 10
  if (rounded === 0) return micrometers(0)
  return `${rounded > 0 ? '+' : '−'}${micrometers(Math.abs(rounded))}`
}

const IN_MICROMETERS: MetricName[] = ['total_length', 'max_path_distance', 'max_euclidean_distance']

export interface CellMetricRow {
  metric: MetricName
  label: string
  v117: string
  v1926: string
  difference: string
}

/** One row per metric for one compartment, in the spec's order. Empty for a cell that was not measured. */
export function cellMetricRows(cell: Cell, compartment: Compartment): CellMetricRow[] {
  const { metrics, differences } = cell
  if (!metrics || !differences) return []
  return (Object.keys(METRIC_LABELS) as MetricName[]).map((metric) => {
    const format = IN_MICROMETERS.includes(metric) ? micrometers : count
    return {
      metric,
      label: METRIC_LABELS[metric],
      v117: format(metrics.v117[compartment][metric]),
      v1926: format(metrics.v1926[compartment][metric]),
      difference: formatDifference(differences[compartment][metric]),
    }
  })
}

export interface LengthRow {
  label: string
  total: string
  dendrite: string
  axon: string
}

/** Added and removed length, in total and by compartment. Empty for a cell that was not measured. */
export function lengthRows(detail: CellDetail): LengthRow[] {
  const { added_um, removed_um } = detail
  if (!added_um || !removed_um) return []
  return [
    { label: 'Added', ...added_um },
    { label: 'Removed', ...removed_um },
  ].map((row) => ({
    label: row.label,
    total: micrometers(row.total),
    dendrite: micrometers(row.dendrite),
    axon: micrometers(row.axon),
  }))
}

/** Net change next to added minus removed (SPEC_V2 §6), as one sentence. null for a cell that was not measured. */
export function netChangeNote(detail: CellDetail): string | null {
  const change = detail.length_change_um
  if (!change) return null
  return (
    `Net change in total length ${signedMicrometers(change.net)}. ` +
    `Added minus removed ${signedMicrometers(change.added_minus_removed)}, ` +
    `a gap of ${signedMicrometers(change.gap)}.`
  )
}

/** The cell's root ids as one sentence. */
export function rootNote(cell: Cell): string {
  if (cell.same_id) return `Root id ${cell.root_id_v1926} at both releases.`
  return `Root id ${cell.root_id_v117} at v117 and ${cell.root_id_v1926} at v1926.`
}

/** Why a cell has no numbers, or null for a measured cell. */
export function unmeasuredNote(detail: CellDetail): string | null {
  if (detail.status === 'not_measured') return `Not measured: ${detail.reason ?? 'no reason given'}.`
  if (detail.status === 'failed') return `Failed: ${detail.error ?? 'no error recorded'}`
  return null
}
