import { useEffect, useState } from 'react'
import { fetchNeurons } from './api.ts'
import type { Neuron, NeuronFilters, NeuronPage, NeuronType } from './api.ts'
import { FIRST_PAGE, SUBREGIONS, hasNext, hasPrevious, nextPage, previousPage, rangeLabel, withFilter } from './browser.ts'

// Props: what the parent hands this component. It reports a click by calling onSelect.
interface Props {
  selectedId: string | null
  onSelect: (neuron: Neuron) => void
}

function NeuronBrowser({ selectedId, onSelect }: Props) {
  // The query is the one thing the user controls here. The page is whatever the API last answered for it.
  const [query, setQuery] = useState<NeuronFilters>(FIRST_PAGE)
  const [page, setPage] = useState<NeuronPage | null>(null)
  const [error, setError] = useState<string | null>(null)

  // Runs after the first draw and again whenever the query changes.
  useEffect(() => {
    let cancelled = false
    fetchNeurons(query)
      .then((answer) => {
        if (cancelled) return
        setPage(answer)
        setError(null)
      })
      .catch((problem: unknown) => {
        if (!cancelled) setError(String(problem))
      })
    // If the query changes again before this answer arrives, this answer is stale: drop it.
    return () => {
      cancelled = true
    }
  }, [query])

  return (
    <section className="browser">
      <div className="filters">
        <label>
          Type
          <select
            value={query.type ?? ''}
            onChange={(event) => setQuery(withFilter(query, { type: (event.target.value || undefined) as NeuronType | undefined }))}
          >
            <option value="">All</option>
            <option value="D1">D1</option>
            <option value="D2">D2</option>
          </select>
        </label>
        <label>
          Subregion
          <select
            value={query.subregion ?? ''}
            onChange={(event) => setQuery(withFilter(query, { subregion: event.target.value || undefined }))}
          >
            <option value="">All</option>
            {SUBREGIONS.map((subregion) => (
              <option key={subregion} value={subregion}>
                {subregion}
              </option>
            ))}
          </select>
        </label>
      </div>

      {error && (
        <p role="alert">
          Can't reach the API ({error}). Is uvicorn running on port 8000?
        </p>
      )}

      {!page && !error && <p>Loading…</p>}

      {page && (
        <>
          <table>
            <thead>
              <tr>
                <th>Neuron</th>
                <th>Type</th>
                <th>Subregion</th>
                <th className="number">Length (µm)</th>
              </tr>
            </thead>
            <tbody>
              {page.neurons.map((neuron) => (
                <tr key={neuron.neuron_id} className={neuron.neuron_id === selectedId ? 'selected' : undefined}>
                  <td>
                    <button type="button" className="link" onClick={() => onSelect(neuron)}>
                      {neuron.neuron_id}
                    </button>
                  </td>
                  <td>{neuron.type ?? '—'}</td>
                  <td>{neuron.subregion ?? '—'}</td>
                  <td className="number">{neuron.total_length.toFixed(1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="pager">
            <button type="button" disabled={!hasPrevious(page)} onClick={() => setQuery(previousPage(query))}>
              Previous
            </button>
            <span>{rangeLabel(page)}</span>
            <button type="button" disabled={!hasNext(page)} onClick={() => setQuery(nextPage(query))}>
              Next
            </button>
          </div>
        </>
      )}
    </section>
  )
}

export default NeuronBrowser

