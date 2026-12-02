import { useEffect, useRef, useState } from 'react'
import Plotly from 'plotly.js-gl3d-dist-min'
import { fetchMorphology } from './api.ts'
import type { Morphology } from './api.ts'
import { ORDER_COLORS, morphologyTraces, sceneLayout } from './traces.ts'

function MorphologyView({ neuronId }: { neuronId: string }) {
  // A ref is a handle on a real page element. Plotly draws into it directly, outside React.
  const plot = useRef<HTMLDivElement>(null)
  const [morphology, setMorphology] = useState<Morphology | null>(null)
  const [error, setError] = useState<string | null>(null)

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

  // 2. Draw whenever the points change. Plotly.react updates the existing plot instead of starting over.
  useEffect(() => {
    if (!plot.current || !morphology) return
    const dark = window.matchMedia('(prefers-color-scheme: dark)').matches
    const traces = morphologyTraces(morphology, dark ? ORDER_COLORS.dark : ORDER_COLORS.light)
    void Plotly.react(plot.current, traces, sceneLayout(dark), { displaylogo: false, responsive: true })
  }, [morphology])

  // 3. When this component leaves the page, let Plotly release what it attached to the element.
  useEffect(() => {
    const element = plot.current
    return () => {
      if (element) Plotly.purge(element)
    }
  }, [])

  return (
    <>
      {error && <p role="alert">Can't load this neuron's points ({error}).</p>}
      {!morphology && !error && <p>Loading…</p>}
      <div ref={plot} className="morphology" />
    </>
  )
}

export default MorphologyView