// Turns the two releases of a cell into what Plotly draws: one cell, colored by what changed.
// Plain data in, plain data out, like traces.ts, so it can be tested without a browser.

import type { CellMorphology } from './api.ts'
import { sceneLayout } from './traces.ts'
import type { Camera, SceneLayout, Trace } from './traces.ts'

const AXON = 2

export type Change = 'kept' | 'added' | 'removed'
type Part = 'dendrite' | 'axon'

// Kept is a quiet gray so the two changes stand out. Added and removed reuse the page's blue and red.
export const CHANGE_COLORS = {
  light: { kept: '#a3a299', added: '#257de0', removed: '#ec4647' },
  dark: { kept: '#77766f', added: '#338ced', removed: '#eb6263' },
}

const LABELS: Record<Change, string> = { kept: 'Kept', added: 'Added', removed: 'Removed' }

// The legend's order: what stayed first, then what v1926 gained, then what it lost.
const ORDER: [Change, Part][] = [
  ['kept', 'dendrite'], ['kept', 'axon'],
  ['added', 'dendrite'], ['added', 'axon'],
  ['removed', 'dendrite'], ['removed', 'axon'],
] // prettier-ignore

/** "Added axon · 24,227.7 µm": what a trace shows and how much of it there is. */
export function overlayLabel(change: Change, part: Part, lengthUm: number): string {
  const length = lengthUm.toLocaleString('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
  return `${LABELS[change]} ${part} · ${length} µm`
}

/**
 * Both releases of one cell as up to six line traces, plus a marker for the soma.
 *
 * Each point contributes one segment, from its parent to itself, as in morphologyTraces. The segment
 * takes the point's own flag and code:
 *   - a v1926 point with a match is kept, and one without is added;
 *   - a v117 point without a match is removed. Its matched points are not drawn again: v1926 already drew them.
 * Dendrite and axon get separate traces, so either can be hidden from the legend.
 */
export function overlayTraces(old: CellMorphology, current: CellMorphology, colors: Record<Change, string>): Trace[] {
  const segments = new Map<string, { x: (number | null)[]; y: (number | null)[]; z: (number | null)[]; length: number }>()

  const add = (m: CellMorphology, i: number, change: Change) => {
    const key = `${change} ${m.type[i] === AXON ? 'axon' : 'dendrite'}`
    let found = segments.get(key)
    if (!found) {
      found = { x: [], y: [], z: [], length: 0 }
      segments.set(key, found)
    }
    const p = m.parent[i]
    // A null after each segment lifts the pen, so one trace can hold many separate segments.
    found.x.push(m.x[p], m.x[i], null)
    found.y.push(m.y[p], m.y[i], null)
    found.z.push(m.z[p], m.z[i], null)
    found.length += Math.hypot(m.x[i] - m.x[p], m.y[i] - m.y[p], m.z[i] - m.z[p])
  }

  for (let i = 1; i < current.parent.length; i++) add(current, i, current.matched[i] ? 'kept' : 'added')
  for (let i = 1; i < old.parent.length; i++) if (!old.matched[i]) add(old, i, 'removed')

  const lines: Trace[] = []
  for (const [change, part] of ORDER) {
    const found = segments.get(`${change} ${part}`)
    if (!found) continue
    const name = overlayLabel(change, part, found.length)
    lines.push({
      type: 'scatter3d',
      mode: 'lines',
      name,
      x: found.x,
      y: found.y,
      z: found.z,
      // What changed is drawn heavier than what stayed.
      line: { color: colors[change], width: change === 'kept' ? 2 : 4 },
      hovertemplate: `${LABELS[change]} ${part}<extra></extra>`,
    })
  }

  const soma: Trace = {
    type: 'scatter3d',
    mode: 'markers',
    name: 'Soma',
    x: [current.x[0]],
    y: [current.y[0]],
    z: [current.z[0]],
    marker: { color: colors.kept, size: 6 },
    hovertemplate: 'Soma<extra></extra>',
  }
  return [soma, ...lines]
}

/**
 * The view a cell opens in. In this dataset y runs down through the cortex, from the surface of the
 * brain toward the white matter, so the camera is turned to put small y at the top of the screen.
 */
export const DEPTH_DOWN: Camera = { up: { x: 0, y: -1, z: 0 }, eye: { x: 0, y: 0, z: -2.2 } }

export interface OverlayLayout extends SceneLayout {
  legend: { orientation: 'h'; x: number; y: number; yanchor: 'bottom' }
}

/**
 * The plot's frame for a cell: v1's, with the legend laid along the top instead of down the side.
 * These cells are wide, and a side legend takes the width they need.
 */
export function overlayLayout(dark: boolean, nucleusId: number, camera: Camera = DEPTH_DOWN): OverlayLayout {
  const layout = sceneLayout(dark, String(nucleusId), camera)
  return { ...layout, margin: { ...layout.margin, t: 64 }, legend: { orientation: 'h', x: 0, y: 1, yanchor: 'bottom' } }
}
