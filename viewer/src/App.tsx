import { useEffect, useState } from 'react'
import { fetchHealth, fetchNeurons } from './api.ts'
import type { Health, NeuronPage } from './api.ts'

function App() {
  // State: what the page knows so far. Calling a setter makes React run App again and redraw.
  const [health, setHealth] = useState<Health | null>(null)
  const [page, setPage] = useState<NeuronPage | null>(null)
  const [error, setError] = useState<string | null>(null)

  // Effect: runs after the first draw. The empty list at the end means "only once".
  useEffect(() => {
    let cancelled = false
    Promise.all([fetchHealth(), fetchNeurons({ limit: 10 })])
      .then(([healthNow, firstPage]) => {
        if (cancelled) return
        setHealth(healthNow)
        setPage(firstPage)
      })
      .catch((problem: unknown) => {
        if (!cancelled) setError(String(problem))
      })
    // Cleanup: if this component goes away before the answer arrives, drop the answer.
    return () => {
      cancelled = true
    }
  }, [])

  if (error) {
    return (
      <main>
        <h1>Dendrometer</h1>
        <p role="alert">
          Can't reach the API ({error}). Is uvicorn running on port 8000?
        </p>
      </main>
    )
  }

  if (!health || !page) {
    return (
      <main>
        <h1>Dendrometer</h1>
        <p>Loading…</p>
      </main>
    )
  }

  return (
    <main>
      <h1>Dendrometer</h1>
      <p>
        {health.neurons.toLocaleString()} neurons measured. Showing the first {page.neurons.length}.
      </p>
      <table>
        <thead>
          <tr>
            <th>Neuron</th>
            <th>Type</th>
            <th>Subregion</th>
            <th className="number">Total length (µm)</th>
            <th className="number">Tips</th>
            <th className="number">Max branch order</th>
          </tr>
        </thead>
        <tbody>
          {page.neurons.map((neuron) => (
            <tr key={neuron.neuron_id}>
              <td>{neuron.neuron_id}</td>
              <td>{neuron.type ?? '—'}</td>
              <td>{neuron.subregion ?? '—'}</td>
              <td className="number">{neuron.total_length.toFixed(1)}</td>
              <td className="number">{neuron.n_tips}</td>
              <td className="number">{neuron.max_branch_order}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </main>
  )
}

export default App