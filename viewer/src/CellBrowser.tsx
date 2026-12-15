import { useEffect, useState } from 'react'
import { fetchCells } from './api.ts'
import type { AxonStrategy, Cell, CellFilters, CellPage, DendriteStrategy } from './api.ts'
import {
  AXON_STRATEGIES,
  DENDRITE_STRATEGIES,
  FIRST_CELL_PAGE,
  cellRangeLabel,
  hasNextCells,
  hasPreviousCells,
  lengthDifference,
  nextCellPage,
  previousCellPage,
  strategyLabel,
  withCellFilter,
} from './cells.ts'

interface Props {
  selectedId: number | null
  onSelect: (cell: Cell) => void
}

// The same shape as NeuronBrowser: the query is what the user controls, the page is what the API last answered.
function CellBrowser({ selectedId, onSelect }: Props) {
  const [query, setQuery] = useState<CellFilters>(FIRST_CELL_PAGE)
  const [page, setPage] = useState<CellPage | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    fetchCells(query)
      .then((answer) => {
        if (cancelled) return
        setPage(answer)
        setError(null)
      })
      .catch((problem: unknown) => {
        if (!cancelled) setError(String(problem))
      })
    return () => {
      cancelled = true
    }
  }, [query])

  return (
    <section className="browser">
      <div className="filters">
        <label>
          Dendrites
          <select
            value={query.strategy_dendrite ?? ''}
            onChange={(event) =>
              setQuery(withCellFilter(query, { strategy_dendrite: (event.target.value || undefined) as DendriteStrategy | undefined }))
            }
          >
            <option value="">All</option>
            {DENDRITE_STRATEGIES.map((strategy) => (
              <option key={strategy} value={strategy}>
                {strategyLabel(strategy)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Axon
          <select
            value={query.strategy_axon ?? ''}
            onChange={(event) =>
              setQuery(withCellFilter(query, { strategy_axon: (event.target.value || undefined) as AxonStrategy | undefined }))
            }
          >
            <option value="">All</option>
            {AXON_STRATEGIES.map((strategy) => (
              <option key={strategy} value={strategy}>
                {strategyLabel(strategy)}
              </option>
            ))}
          </select>
        </label>
        <label>
          <input
            type="checkbox"
            checked={query.has_morphology === true}
            // Unchecked means "don't filter", not "only cells without one", so the filter is removed rather than set to false.
            onChange={(event) => setQuery(withCellFilter(query, { has_morphology: event.target.checked || undefined }))}
          />
          With a 3D view
        </label>
      </div>

      {error && (
        <p role="alert">
          Can't load the cells ({error}). Has <code>dendrometer microns</code> been run, and is uvicorn on port 8000?
        </p>
      )}

      {!page && !error && <p>Loading…</p>}

      {page && (
        <>
          <table>
            <thead>
              <tr>
                <th rowSpan={2}>Nucleus</th>
                <th colSpan={2} className="group">
                  How it was corrected
                </th>
                <th colSpan={2} className="group">
                  Length at v117 against v1926
                </th>
                <th rowSpan={2}>3D</th>
              </tr>
              <tr>
                <th className="group">Dendrites</th>
                <th>Axon</th>
                <th className="number group">Dendrites</th>
                <th className="number">Axon</th>
              </tr>
            </thead>
            <tbody>
              {page.cells.map((cell) => (
                <tr key={cell.nucleus_id} className={cell.nucleus_id === selectedId ? 'selected' : undefined}>
                  <td>
                    <button type="button" className="link" onClick={() => onSelect(cell)}>
                      {cell.nucleus_id}
                    </button>
                  </td>
                  <td className="group">{strategyLabel(cell.strategy_dendrite)}</td>
                  <td>{strategyLabel(cell.strategy_axon)}</td>
                  <td className="number group">{lengthDifference(cell, 'dendrite')}</td>
                  <td className="number">{lengthDifference(cell, 'axon')}</td>
                  <td>{cell.has_morphology ? 'Yes' : ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="pager">
            <button type="button" disabled={!hasPreviousCells(page)} onClick={() => setQuery(previousCellPage(query))}>
              Previous
            </button>
            <span>{cellRangeLabel(page)}</span>
            <button type="button" disabled={!hasNextCells(page)} onClick={() => setQuery(nextCellPage(query))}>
              Next
            </button>
          </div>
        </>
      )}
    </section>
  )
}

export default CellBrowser
