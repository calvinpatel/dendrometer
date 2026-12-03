import { useEffect, useRef, useState } from 'react'
import Plotly from 'plotly.js-gl3d-dist-min'
import { fetchMorphology, fetchSholl } from './api.ts'
import type { Morphology, Neuron, ShollProfile } from './api.ts'
import { shollStepFor, shollTraces } from './sholl.ts'
import { ORDER_COLORS, cameraFor, morphologyTraces, rememberCamera, sceneLayout } from './traces.ts'
import type { SceneLayout } from './traces.ts'

function MorphologyView({ neuron }: { neuron: Neuron }) {
  // A ref is a handle on a real page element. Plotly draws into it directly, outside React.
  const plot = useRef<HTMLDivElement>(null)
  // The layout Plotly is holding, and whether we are listening for its view changes yet.
  // Refs, not state: changing them must not redraw anything.
  const drawn = useRef<SceneLayout | null>(null)
  const listening = useRef(false)
  const [morphology, setMorphology] = useState<Morphology | null>(null)
  const [showSholl, setShowSholl] = useState(false)
  const [sholl, setSholl] = useState<ShollProfile | null>(null)
  const [error, setError] = useState<string | null>(null)

  const neuronId = neuron.neuron_id
  const step = shollStepFor(neuron.max_euclidean_distance)

  // 1. Fetch the points whenever a different neuron is selected.
  useEffect(() => {
    let cancelled = false
    fetchMorphology(neuronId)
      .then((answer) => {
        if (cancelled) return
        setMorphology(answer)
        setError(null)
      })
      .catch((problem: unknown) => {
        if (!cancelled) setError(String(problem))
      })
    return () => {
      cancelled = true
    }
  }, [neuronId])

  // 2. Fetch the Sholl profile, but only while the overlay is switched on.
  useEffect(() => {
    if (!showSholl) return
    let cancelled = false
    fetchSholl(neuronId, step)
      .then((answer) => {
        if (!cancelled) setSholl(answer)
      })
      .catch((problem: unknown) => {
        if (!cancelled) setError(String(problem))
      })
    return () => {
      cancelled = true
    }
  }, [neuronId, step, showSholl])

  // 3. Draw whenever anything on the plot changes. Plotly.react updates the existing plot instead of starting over.
  useEffect(() => {
    if (!plot.current || !morphology) return
    const dark = window.matchMedia('(prefers-color-scheme: dark)').matches
    const traces = morphologyTraces(morphology, dark ? ORDER_COLORS.dark : ORDER_COLORS.light)
    // A profile left over from the previous neuron is not drawn: its id won't match.
    if (showSholl && sholl && sholl.neuron_id === morphology.neuron_id) {
      traces.push(...shollTraces(sholl, [morphology.x[0], morphology.y[0], morphology.z[0]]))
    }
    // Redrawing the same neuron keeps the user's camera; a different neuron starts from the default view.
    const layout = sceneLayout(dark, morphology.neuron_id, cameraFor(drawn.current, morphology.neuron_id))
    drawn.current = layout
    void Plotly.react(plot.current, traces, layout, { displaylogo: false, responsive: true }).then((element) => {
      if (listening.current) return
      listening.current = true
      // Plotly reports the camera while the user drags and when they let go. Writing it onto the
      // layout Plotly holds means a resize, which re-reads that layout, keeps the view too.
      const remember = (change: Record<string, unknown>) => {
        if (drawn.current) rememberCamera(drawn.current, change)
      }
      element.on('plotly_relayouting', remember)
      element.on('plotly_relayout', remember)
    })
  }, [morphology, sholl, showSholl])

  // 4. When this component leaves the page, let Plotly release what it attached to the element.
  useEffect(() => {
    const element = plot.current
    return () => {
      if (element) Plotly.purge(element)
      listening.current = false // purge removed the listeners, so the next draw must add them again
    }
  }, [])

  return (
    <>
      <label className="toggle">
        <input type="checkbox" checked={showSholl} onChange={(event) => setShowSholl(event.target.checked)} />
        Sholl spheres every {step} µm
      </label>
      {error && <p role="alert">Can't load this neuron's data ({error}).</p>}
      {!morphology && !error && <p>Loading…</p>}
      <div ref={plot} className="morphology" />
    </>
  )
}

export default MorphologyView