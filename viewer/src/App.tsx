import { useState } from 'react'
import type { Neuron } from './api.ts'
import MetricsPanel from './MetricsPanel.tsx'
import MorphologyView from './MorphologyView.tsx'
import NeuronBrowser from './NeuronBrowser.tsx'
import Proofreading from './Proofreading.tsx'
import Summary from './Summary.tsx'

type View = 'neurons' | 'summary' | 'proofreading'

function App() {
  // The selected neuron lives here, in the parent, because both halves of the page need it.
  const [selected, setSelected] = useState<Neuron | null>(null)
  const [view, setView] = useState<View>('neurons')
  const [expanded, setExpanded] = useState(false)

  return (
    <main>
      <header>
        <h1>Dendrometer</h1>
        <nav>
          <button type="button" aria-pressed={view === 'neurons'} onClick={() => setView('neurons')}>
            Neurons
          </button>
          <button type="button" aria-pressed={view === 'summary'} onClick={() => setView('summary')}>
            D1 vs. D2
          </button>
          <button type="button" aria-pressed={view === 'proofreading'} onClick={() => setView('proofreading')}>
            Proofreading
          </button>
        </nav>
      </header>

      {/* Hidden, not removed: the list keeps its page and filters, and the plot keeps its camera. */}
      <div className={expanded ? 'layout expanded' : 'layout'} hidden={view !== 'neurons'}>
        <NeuronBrowser selectedId={selected?.neuron_id ?? null} onSelect={setSelected} />
        <section className="detail">
          {selected ? (
            <>
              <div className="detail-head">
                <h2>{selected.neuron_id}</h2>
                {/* aria-pressed tells a screen reader this button is a switch and which way it is set. */}
                <button type="button" aria-pressed={expanded} onClick={() => setExpanded(!expanded)}>
                  {expanded ? 'Show list' : 'Expand'}
                </button>
              </div>
              <p>
                {selected.type ?? 'No type'} · {selected.subregion ?? 'No subregion'} ·{' '}
                {selected.in_cohort ? 'in the cohort' : 'outside the cohort'}
              </p>
              <MetricsPanel neuron={selected} />
              <MorphologyView neuron={selected} />
            </>
          ) : (
            <p>Pick a neuron from the list.</p>
          )}
        </section>
      </div>

      {view === 'summary' && <Summary />}

      {/* Hidden, not removed, like the neurons: the list keeps its page and filters. */}
      <div hidden={view !== 'proofreading'}>
        <Proofreading />
      </div>
    </main>
  )
}

export default App