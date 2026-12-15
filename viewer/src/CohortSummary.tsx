import { useEffect, useState } from 'react'
import { fetchCohortSummary, fetchValidation } from './api.ts'
import type { CohortSummary as Summary, Compartment, Validation } from './api.ts'
import { axonNote, chartRows, headline, seriesOf, tableCell, tierLines } from './cohort.ts'
import type { ChartMark, ChartRow, Series, TableCell } from './cohort.ts'

// The chart's geometry, in the SVG's own units. The SVG scales to the width it is given.
const WIDTH = 760
const LABELS = 176 // the metric names down the left
const GAP = 28 // between the two panels
const PANEL = (WIDTH - LABELS - GAP - 12) / 2
const TOP = 26 // the panel titles
const LANE = 16 // one group's line within a row, and the height of what the pointer can land on
const ROW = 3 * LANE + 12
const TICKS = [0, 0.25, 0.5, 0.75, 1] // -100%, -50%, 0, +50%, +100% across a panel
const TICK_LABELS = ['−100%', '−50%', '0', '+50%', '+100%']
const TICK_ANCHORS = ['start', 'middle', 'middle', 'middle', 'end'] as const

const PANELS: { compartment: Compartment; title: string; left: number }[] = [
  { compartment: 'dendrite', title: 'Dendrites', left: LABELS },
  { compartment: 'axon', title: 'Axon', left: LABELS + PANEL + GAP },
]

/** What the pointer or the keyboard is on: one group's mark, and where to put its tooltip. */
interface Hover {
  key: string
  title: string
  mark: ChartMark
  left: number // percent of the chart's width
  top: number // percent of its height
}

/** Differences by strategy: for each metric, each group's quartile range as a line and its median as a dot. */
function DifferenceChart({ rows, series }: { rows: ChartRow[]; series: Record<Compartment, Series[]> }) {
  const [hover, setHover] = useState<Hover | null>(null)
  const height = TOP + rows.length * ROW + 44
  const bottom = TOP + rows.length * ROW

  return (
    <div className="chart">
      <svg viewBox={`0 0 ${WIDTH} ${height}`} role="img" aria-label="Differences between v117 and v1926 by how each cell was corrected">
        {PANELS.map(({ compartment, title, left }) => (
          <g key={compartment}>
            <text x={left} y={14} className="chart-title">
              {title}
            </text>
            {TICKS.map((tick, i) => (
              <g key={tick}>
                {/* Zero is the baseline, so it is drawn a step stronger than the grid. */}
                <line x1={left + tick * PANEL} x2={left + tick * PANEL} y1={TOP} y2={bottom} className={tick === 0.5 ? 'chart-zero' : 'chart-grid'} />
                {/* The two end labels sit inside the panel, so neighbors across the gap do not run together. */}
                <text x={left + tick * PANEL} y={bottom + 16} textAnchor={TICK_ANCHORS[i]} className="chart-tick">
                  {TICK_LABELS[i]}
                </text>
              </g>
            ))}
            <text x={left + PANEL / 2} y={bottom + 36} textAnchor="middle" className="chart-tick">
              v117 against v1926
            </text>
          </g>
        ))}

        {rows.map((row, r) => {
          const middle = TOP + r * ROW + ROW / 2
          return (
            <g key={row.metric}>
              {r > 0 && <line x1={0} x2={WIDTH} y1={TOP + r * ROW} y2={TOP + r * ROW} className="chart-grid" />}
              <text x={0} y={middle} dominantBaseline="middle" className="chart-label">
                {row.label}
              </text>
              {PANELS.map(({ compartment, title, left }) => {
                const marks = row[compartment]
                return marks.map((mark, lane) => {
                  // The lanes of a row are centered on it: one above and one below for two groups, and so on.
                  const y = middle + (lane - (marks.length - 1) / 2) * LANE
                  const key = `${row.metric} ${compartment} ${mark.strategy}`
                  const name = series[compartment].find((s) => s.strategy === mark.strategy)?.label ?? mark.strategy
                  const show = () =>
                    setHover({
                      key,
                      title: `${title}, ${name.toLowerCase()} · ${row.label}`,
                      mark,
                      left: ((left + mark.median * PANEL) / WIDTH) * 100,
                      top: (y / height) * 100,
                    })
                  return (
                    <g key={key} className={`series-${mark.slot}${hover?.key === key ? ' active' : ''}`}>
                      <line x1={left + mark.q1 * PANEL} x2={left + mark.q3 * PANEL} y1={y} y2={y} className="chart-range" />
                      <circle cx={left + mark.median * PANEL} cy={y} r={4.5} className="chart-median" />
                      {/* The thing the pointer and the Tab key land on: the whole lane, far bigger than the mark. */}
                      <rect
                        x={left}
                        y={y - LANE / 2}
                        width={PANEL}
                        height={LANE}
                        className="chart-hit"
                        tabIndex={0}
                        aria-label={`${title}, ${name}, ${row.label}: median ${mark.value}, quartiles ${mark.range}, ${mark.cells}`}
                        onPointerEnter={show}
                        onPointerLeave={() => setHover(null)}
                        onFocus={show}
                        onBlur={() => setHover(null)}
                      />
                    </g>
                  )
                })
              })}
            </g>
          )
        })}
      </svg>

      {hover && (
        <div className="chart-tip" style={{ left: `${hover.left}%`, top: `${hover.top}%` }}>
          <strong>{hover.mark.value}</strong> median
          <br />
          {hover.mark.range}
          <br />
          <span>
            {hover.title} · {hover.mark.cells}
          </span>
        </div>
      )}
    </div>
  )
}

/** A legend entry's key: the same short line and dot the chart draws. */
function Key({ slot }: { slot: number }) {
  return (
    <svg viewBox="0 0 26 12" className={`key series-${slot}`} aria-hidden="true">
      <line x1={2} x2={24} y1={6} y2={6} className="chart-range" />
      <circle cx={13} cy={6} r={4.5} className="chart-median" />
    </svg>
  )
}

/** One group's median over its quartiles, or a dash where the group has no difference on this metric. */
function SummaryCell({ cell, first }: { cell: TableCell | null; first: boolean }) {
  return (
    <td className={first ? 'number group' : 'number'}>
      {cell ? (
        <>
          {cell.median}
          <small>{cell.range}</small>
        </>
      ) : (
        '—'
      )}
    </td>
  )
}

function CohortSummary() {
  const [summary, setSummary] = useState<Summary | null>(null)
  const [validation, setValidation] = useState<Validation | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    Promise.all([fetchCohortSummary(), fetchValidation()])
      .then(([cohort, tiers]) => {
        if (cancelled) return
        setSummary(cohort)
        setValidation(tiers)
      })
      .catch((problem: unknown) => {
        if (!cancelled) setError(String(problem))
      })
    return () => {
      cancelled = true
    }
  }, [])

  if (error) return <p role="alert">Can't load the cohort's summary ({error}).</p>
  if (!summary || !validation) return <p>Loading…</p>

  const series = { dendrite: seriesOf(summary.groups, 'dendrite'), axon: seriesOf(summary.groups, 'axon') }
  const rows = chartRows(summary.groups)
  const left = axonNote(summary)

  return (
    <div className="cohort">
      <h2>The first public release against the reference</h2>
      <p>{headline(summary)} Pick a cell from the list to see it at both.</p>
      <p className="note">
        Each line runs from the lower to the upper quartile of a group's cells, and the dot is the median. Left of zero the cells had
        less at v117 than at v1926, and right of zero they had more. Cells are grouped by how MICrONS corrected them. {left}
      </p>

      <div className="legend">
        {PANELS.map(({ compartment, title }) => (
          <span key={compartment}>
            {title}:
            {series[compartment].map((entry) => (
              <span key={entry.strategy} className="legend-entry">
                <Key slot={entry.slot} />
                {entry.label} ({entry.cells.toLocaleString('en-US')})
              </span>
            ))}
          </span>
        ))}
      </div>

      <DifferenceChart rows={rows} series={series} />

      {/* The same numbers as text: a chart's colors should never be the only way to read it. */}
      <table className="cohort-table">
        <caption>Median difference, with the quartiles under it</caption>
        <thead>
          <tr>
            <th />
            {PANELS.map(({ compartment, title }) => (
              <th key={compartment} colSpan={series[compartment].length} className="group">
                {title}
              </th>
            ))}
          </tr>
          <tr>
            <th>Metric</th>
            {PANELS.flatMap(({ compartment }) =>
              series[compartment].map((entry, i) => (
                <th key={entry.strategy} className={i === 0 ? 'number group' : 'number'}>
                  {entry.label}
                </th>
              )),
            )}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.metric}>
              <td>{row.label}</td>
              {PANELS.flatMap(({ compartment }) =>
                series[compartment].map((entry, i) => (
                  <SummaryCell key={entry.strategy} first={i === 0} cell={tableCell(summary.groups, compartment, entry.strategy, row.metric)} />
                )),
              )}
            </tr>
          ))}
        </tbody>
      </table>

      <h3>Validation</h3>
      <ul className="tiers">
        {tierLines(validation).map((tier) => (
          <li key={tier.name}>
            {tier.passed ? '✓' : '✗'} {tier.name} {tier.passed ? 'passed' : 'failed'}: {tier.detail}
          </li>
        ))}
      </ul>
    </div>
  )
}

export default CohortSummary
