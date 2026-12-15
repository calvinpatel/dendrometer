import { useEffect, useRef, useState } from 'react'
import Plotly from 'plotly.js-gl3d-dist-min'
import { fetchCellMorphology } from './api.ts'
import type { Cell, CellMorphology } from './api.ts'
import { CHANGE_COLORS, overlayLayout, overlayTraces } from './overlay.ts'
import type { OverlayLayout } from './overlay.ts'
import { cameraFor, rememberCamera } from './traces.ts'

// The same three steps as MorphologyView: fetch, draw, clean up. Here the fetch is two answers, one per release.
// `shown` is false while the panel shows the numbers. The plot stays on the page then, hidden, so that
// coming back finds the camera and the legend as they were left.
function CellView({ cell, shown }: { cell: Cell; shown: boolean }) {
  const plot = useRef<HTMLDivElement>(null)
  const drawn = useRef<OverlayLayout | null>(null)
  const listening = useRef(false)
  const [releases, setReleases] = useState<{ old: CellMorphology; current: CellMorphology } | null>(null)
  const [error, setError] = useState<string | null>(null)

  const nucleusId = cell.nucleus_id
  // Releases left over from the previous cell are not drawn: their id won't match.
  const mine = releases?.current.nucleus_id === nucleusId ? releases : null
  const loaded = mine !== null

  // 1. Fetch both releases when a cell is first shown. Promise.all waits for the two together.
  //    Nothing is fetched while the numbers are showing, or for a cell that is already here.
  useEffect(() => {
    if (!shown || loaded) return
    let cancelled = false
    Promise.all([fetchCellMorphology(nucleusId, 117), fetchCellMorphology(nucleusId, 1926)])
      .then(([old, current]) => {
        if (cancelled) return
        setReleases({ old, current })
        setError(null)
      })
      .catch((problem: unknown) => {
        if (!cancelled) setError(String(problem))
      })
    return () => {
      cancelled = true
    }
  }, [nucleusId, shown, loaded])

  // 2. Draw when the answers arrive, and again when the plot comes back into view, in case the window
  //    changed size meanwhile. Plotly.react updates the existing plot instead of starting over.
  useEffect(() => {
    if (!plot.current || !mine || !shown) return
    const dark = window.matchMedia('(prefers-color-scheme: dark)').matches
    const traces = overlayTraces(mine.old, mine.current, dark ? CHANGE_COLORS.dark : CHANGE_COLORS.light)
    // Redrawing the same cell keeps the user's camera; a different cell starts from the default view.
    const layout = overlayLayout(dark, nucleusId, cameraFor(drawn.current, String(nucleusId)))
    drawn.current = layout
    void Plotly.react(plot.current, traces, layout, { displaylogo: false, responsive: true }).then((element) => {
      if (listening.current) return
      listening.current = true
      const remember = (change: Record<string, unknown>) => {
        if (drawn.current) rememberCamera(drawn.current, change)
      }
      element.on('plotly_relayouting', remember)
      element.on('plotly_relayout', remember)
    })
  }, [mine, nucleusId, shown])

  // 3. When this component leaves the page, let Plotly release what it attached to the element.
  useEffect(() => {
    const element = plot.current
    return () => {
      if (element) Plotly.purge(element)
      listening.current = false
    }
  }, [])

  return (
    <>
      {error && <p role="alert">Can't load this cell's skeletons ({error}).</p>}
      {!mine && !error && <p>Loading…</p>}
      {/* Kept on the page while the next cell loads, but not shown: the last cell's drawing under a new name would mislead. */}
      <div ref={plot} className="morphology cell-view" style={{ visibility: mine ? 'visible' : 'hidden' }} />
    </>
  )
}

export default CellView
