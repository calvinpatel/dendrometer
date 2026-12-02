import { useState } from 'react'
import type { Neuron } from './api.ts'
import NeuronBrowser from './NeuronBrowser.tsx'
import MorphologyView from './MorphologyView.tsx'

function App() {
  // The selected neuron lives here, in the parent, because both halves of the page need it.
  const [selected, setSelected] = useState<Neuron | null>(null)

  return (
    <main>
      <h1>Dendrometer</h1>
      <div className="layout">
        <NeuronBrowser selectedId={selected?.neuron_id ?? null} onSelect={setSelected} />
        <section className="detail">
          {selected ? (
            <>
              <h2>{selected.neuron_id}</h2>
              <p>
                {selected.type ?? 'No type'} · {selected.subregion ?? 'No subregion'} ·{' '}
                {selected.in_cohort ? 'in the cohort' : 'outside the cohort'}
              </p>
              <MorphologyView neuronId={selected.neuron_id} />
            </>
          ) : (
            <p>Pick a neuron from the list.</p>
          )}
        </section>
      </div>
    </main>
  )
}

export default App