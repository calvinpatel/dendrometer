// The cohort summary as the Proofreading page shows it: a chart of differences by strategy, the same
// numbers as a table, and a few sentences. Plain data in, plain data out, so it is tested without a page.

import type { CohortSummary, Compartment, GroupSummary, MetricName, TierReport, Validation } from './api.ts'
import { AXON_STRATEGIES, DENDRITE_STRATEGIES, formatDifference, strategyLabel } from './cells.ts'
import { METRIC_LABELS, micrometers } from './metrics.ts'

/** The chart runs from this far below zero to this far above it, in percent. A cell cannot be more than 100% short. */
export const CHART_LIMIT = 100

/** Where a difference sits across the chart: 0 at −100%, 0.5 at zero, 1 at +100%. Anything beyond is held at the edge. */
export function xFraction(percent: number): number {
  const held = Math.max(-CHART_LIMIT, Math.min(CHART_LIMIT, percent))
  return (held + CHART_LIMIT) / (2 * CHART_LIMIT)
}

/** One group as the legend names it. `slot` picks its color: 1, 2 or 3, fixed for each strategy. */
export interface Series {
  strategy: string
  label: string
  slot: number
  cells: number
}

/**
 * The groups of one compartment, most thoroughly corrected first.
 *
 * A strategy keeps its slot whether or not the others are present, so a color always means the same strategy.
 */
export function seriesOf(groups: GroupSummary[], compartment: Compartment): Series[] {
  const order: readonly string[] = compartment === 'dendrite' ? DENDRITE_STRATEGIES : AXON_STRATEGIES
  return order.flatMap((strategy, i) => {
    const found = groups.find((group) => group.compartment === compartment && group.strategy === strategy && group.metric === 'total_length')
    return found ? [{ strategy, label: strategyLabel(strategy), slot: i + 1, cells: found.n_cells }] : []
  })
}

/** One group's quartile range and median on one metric, placed across the chart. */
export interface ChartMark {
  strategy: string
  slot: number
  q1: number // 0 to 1 across the chart
  median: number
  q3: number
  value: string // what the tooltip leads with: "−82.8%"
  range: string // "−96.4% to −52.8%"
  cells: string // "731 cells"
}

export interface ChartRow {
  metric: MetricName
  label: string
  dendrite: ChartMark[]
  axon: ChartMark[]
}

function marksFor(groups: GroupSummary[], compartment: Compartment, metric: MetricName): ChartMark[] {
  return seriesOf(groups, compartment).flatMap(({ strategy, slot }) => {
    const group = groups.find((g) => g.compartment === compartment && g.strategy === strategy && g.metric === metric)
    // A group where no cell has a difference on this metric has nothing to draw.
    if (!group || group.median === null || group.q1 === null || group.q3 === null) return []
    return [
      {
        strategy,
        slot,
        q1: xFraction(group.q1),
        median: xFraction(group.median),
        q3: xFraction(group.q3),
        value: formatDifference(group.median),
        range: `${formatDifference(group.q1)} to ${formatDifference(group.q3)}`,
        cells: `${group.n_cells.toLocaleString('en-US')} cells`,
      },
    ]
  })
}

/** One row per metric, in the spec's order, with each compartment's groups side by side. */
export function chartRows(groups: GroupSummary[]): ChartRow[] {
  return (Object.keys(METRIC_LABELS) as MetricName[]).map((metric) => ({
    metric,
    label: METRIC_LABELS[metric],
    dendrite: marksFor(groups, 'dendrite', metric),
    axon: marksFor(groups, 'axon', metric),
  }))
}

export interface TableCell {
  median: string // "−0.9%"
  range: string // "−6.7% to +5.8%": the quartiles
}

/** A group's median and quartiles on one metric, for the table. null when no cell has a difference. */
export function tableCell(groups: GroupSummary[], compartment: Compartment, strategy: string, metric: MetricName): TableCell | null {
  const group = groups.find((g) => g.compartment === compartment && g.strategy === strategy && g.metric === metric)
  if (!group || group.median === null) return null
  return { median: formatDifference(group.median), range: `${formatDifference(group.q1)} to ${formatDifference(group.q3)}` }
}

/** The cohort in two sentences. */
export function headline(summary: CohortSummary): string {
  const { cells, length_change_um: change } = summary
  const measured = `${cells.measured.toLocaleString('en-US')} of the ${cells.cohort.toLocaleString('en-US')} cohort cells are measured at both releases.`
  if (change.added_median === null || change.removed_median === null) return measured
  return `${measured} Between v117 and v1926, a cell gained a median of ${micrometers(change.added_median)} and lost a median of ${micrometers(change.removed_median)}.`
}

/** Who the axon groups leave out, or null when they leave out no one. */
export function axonNote(summary: CohortSummary): string | null {
  const { strategy_none, no_axon_at_v1926 } = summary.axon_left_out
  if (strategy_none + no_axon_at_v1926 === 0) return null
  return `The axon groups leave out ${strategy_none} cells with no axon strategy and ${no_axon_at_v1926} with no axon at v1926.`
}

export interface TierLine {
  name: string // "Tier 5"
  passed: boolean
  detail: string // the names of its checks, and how many were skipped
}

/** Tiers 5 to 7 as one line each. Empty when the server has no MICrONS results. */
export function tierLines(validation: Validation): TierLine[] {
  const tiers: [string, TierReport | undefined][] = [
    ['Tier 5', validation.tier5],
    ['Tier 6', validation.tier6],
    ['Tier 7', validation.tier7],
  ]
  return tiers.flatMap(([name, report]) => {
    if (!report) return []
    const ran = report.checks.filter((check) => check.status !== 'skipped')
    const skipped = report.checks.length - ran.length
    const names = ran.map((check) => check.name).join('; ') || 'no check ran here'
    return [{ name, passed: report.passed, detail: skipped ? `${names} (${skipped} skipped: they need the full cohort)` : names }]
  })
}
