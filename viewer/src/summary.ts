// The D1 vs. D2 summary as the page shows it: one formatted row per metric.

import type { MetricComparison } from './api.ts'
import { METRIC_LABELS } from './metrics.ts'

export interface SummaryRow {
  metric: string
  label: string
  ours: string // percent change on Dendrometer's metrics, e.g. "−6.0%"
  lab: string // the same analysis on the lab's values
  oursP: string
  labP: string
  significant: string // "Yes" or "No", with the lab's answer added when the two differ
  bar: number // ours as a share of the largest change in the table, from −1 to 1
}

/** A signed percentage to one decimal place, with a real minus sign: "−6.0%", "+3.4%", "0.0%". */
export function formatPercent(value: number): string {
  const rounded = Math.round(value * 10) / 10
  if (rounded === 0) return '0.0%'
  return `${rounded > 0 ? '+' : '−'}${Math.abs(rounded).toFixed(1)}%`
}

/** An adjusted p-value to two significant figures: "0.0081", "0.071", "1". Very small ones read "< 0.0001". */
export function formatP(p: number): string {
  if (p < 0.0001) return '< 0.0001'
  return String(Number(p.toPrecision(2)))
}

/** One row per metric, from the largest decrease to the largest increase. */
export function summaryRows(overall: MetricComparison[]): SummaryRow[] {
  const largest = Math.max(...overall.map((entry) => Math.abs(entry.ours.percent_change)), 0)
  return [...overall]
    .sort((a, b) => a.ours.percent_change - b.ours.percent_change)
    .map((entry) => {
      const yesNo = (flag: boolean) => (flag ? 'Yes' : 'No')
      return {
        metric: entry.metric,
        label: METRIC_LABELS[entry.metric] ?? entry.metric,
        ours: formatPercent(entry.ours.percent_change),
        lab: formatPercent(entry.lab.percent_change),
        oursP: formatP(entry.ours.p_adjusted),
        labP: formatP(entry.lab.p_adjusted),
        significant: entry.same_significance
          ? yesNo(entry.ours.significant)
          : `${yesNo(entry.ours.significant)} (lab: ${yesNo(entry.lab.significant)})`,
        bar: largest === 0 ? 0 : entry.ours.percent_change / largest,
      }
    })
}