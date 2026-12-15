import { useEffect, useState } from 'react'
import { fetchCell } from './api.ts'
import type { Cell, CellDetail } from './api.ts'
import { cellMetricRows, lengthRows, netChangeNote, rootNote, strategyLabel, unmeasuredNote } from './cells.ts'
import CellView from './CellView.tsx'

/** The eight metrics at both releases, dendrites beside axon. The numbers are already in the list's answer. */
function MetricsTable({ cell }: { cell: Cell }) {
  const dendrite = cellMetricRows(cell, 'dendrite')
  const axon = cellMetricRows(cell, 'axon')
  return (
    <table>
      <thead>
        <tr>
          <th />
          <th colSpan={3} className="group">
            Dendrites
          </th>
          <th colSpan={3} className="group">
            Axon
          </th>
        </tr>
        <tr>
          <th>Metric</th>
          <th className="number group">v117</th>
          <th className="number">v1926</th>
          <th className="number">Difference</th>
          <th className="number group">v117</th>
          <th className="number">v1926</th>
          <th className="number">Difference</th>
        </tr>
      </thead>
      <tbody>
        {dendrite.map((row, i) => (
          <tr key={row.metric}>
            <td>{row.label}</td>
            <td className="number group">{row.v117}</td>
            <td className="number">{row.v1926}</td>
            <td className="number">{row.difference}</td>
            <td className="number group">{axon[i].v117}</td>
            <td className="number">{axon[i].v1926}</td>
            <td className="number">{axon[i].difference}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function CellPanel({ cell, onClose }: { cell: Cell; onClose: () => void }) {
  // The list's answer has the metrics. Added and removed length, the issues and the reasons come from the cell's own.
  const [detail, setDetail] = useState<CellDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  // Which half of the panel is showing. It is kept from one cell to the next, so a visitor can flip through cells in 3D.
  const [wants3d, setWants3d] = useState(true)
  const drawing = wants3d && cell.has_morphology

  useEffect(() => {
    let cancelled = false
    fetchCell(cell.nucleus_id)
      .then((answer) => {
        if (cancelled) return
        setDetail(answer)
        setError(null)
      })
      .catch((problem: unknown) => {
        if (!cancelled) setError(String(problem))
      })
    return () => {
      cancelled = true
    }
  }, [cell.nucleus_id])

  // A detail left over from the previous cell is not shown: its id won't match.
  const mine = detail?.nucleus_id === cell.nucleus_id ? detail : null
  const issues = mine?.issues ? [...mine.issues.v117.map((issue) => `v117: ${issue.detail}`), ...mine.issues.v1926.map((issue) => `v1926: ${issue.detail}`)] : []

  return (
    <>
      <button type="button" className="link" onClick={onClose}>
        ← The whole cohort
      </button>
      <div className="detail-head">
        <h2>Nucleus {cell.nucleus_id}</h2>
        <div className="switch">
          <button
            type="button"
            aria-pressed={drawing}
            disabled={!cell.has_morphology}
            title={cell.has_morphology ? undefined : "This cell's skeletons are not on the server"}
            onClick={() => setWants3d(true)}
          >
            3D view
          </button>
          <button type="button" aria-pressed={!drawing} onClick={() => setWants3d(false)}>
            Numbers
          </button>
        </div>
      </div>
      <p>
        Dendrites: {strategyLabel(cell.strategy_dendrite).toLowerCase()} · Axon: {strategyLabel(cell.strategy_axon).toLowerCase()}
      </p>
      <p className="ids">{rootNote(cell)}</p>
      {error && <p role="alert">Can't load this cell ({error}).</p>}

      {/* Hidden, not removed, while the numbers show: the plot keeps its camera and what was hidden in its legend. */}
      {cell.has_morphology && (
        <div hidden={!drawing}>
          <p className="note">
            Both releases drawn as one cell. Gray is in both, blue was added by v1926, and red was in v117 and is gone. Click a
            legend entry to hide it.
          </p>
          <CellView cell={cell} shown={drawing} />
        </div>
      )}

      {drawing ? null : cell.status === 'ok' ? (
        <>
          <p className="note">
            v117 is the first public release and v1926 is the reference. A negative difference means the cell had less at v117.
          </p>
          <div className="cell-tables">
            <MetricsTable cell={cell} />
            {mine && (
              <table>
                <thead>
                  <tr>
                    <th>Length</th>
                    <th className="number">Total</th>
                    <th className="number">Dendrite</th>
                    <th className="number">Axon</th>
                  </tr>
                </thead>
                <tbody>
                  {lengthRows(mine).map((row) => (
                    <tr key={row.label}>
                      <td>{row.label}</td>
                      <td className="number">{row.total}</td>
                      <td className="number">{row.dendrite}</td>
                      <td className="number">{row.axon}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
          {mine && <p className="note">{netChangeNote(mine)}</p>}
          {issues.length > 0 && (
            <ul className="issues">
              {issues.map((issue) => (
                <li key={issue}>{issue}</li>
              ))}
            </ul>
          )}
        </>
      ) : (
        <p>{mine ? unmeasuredNote(mine) : 'Loading…'}</p>
      )}
    </>
  )
}

export default CellPanel
