// Turns a morphology into what Plotly draws. Plain data in, plain data out: no Plotly import,
// so this file can be tested without a browser.

import type { Morphology } from './api.ts'

const DENDRITE = 3

/** Orders at or above this share the last color. 65 of the 2,465 snapshot neurons go higher. */
export const ORDER_CAP = 7

// The viridis colormap, trimmed per background so every step stays readable against the page.
// Order 0 sits nearest the background's own lightness and each order steps away from it, changing
// hue as well as lightness: one blue ramp was tried first and its steps were too alike on thin lines.
export const ORDER_COLORS = {
  light: ['#5ec962', '#2db27d', '#1f998a', '#277f8e', '#32658e', '#3f4788', '#482677', '#440154'],
  dark: ['#3e4989', '#31678e', '#26828e', '#1e9d89', '#35b779', '#6ccd5a', '#b5de2b', '#fde725'],
}

const SOMA_COLOR = '#888780'

/** One thing Plotly draws: a set of 3D lines, or a set of 3D markers. */
export interface Trace {
  type: 'scatter3d'
  mode: 'lines' | 'markers'
  name: string
  x: (number | null)[]
  y: (number | null)[]
  z: (number | null)[]
  line?: { color: string; width: number }
  marker?: { color: string; size: number }
  hovertemplate: string
  opacity?: number
  legendgroup?: string // traces in one group share a legend entry
  showlegend?: boolean
}

export function orderLabel(order: number): string {
  return order >= ORDER_CAP ? `Order ${ORDER_CAP}+` : `Order ${order}`
}

/**
 * One line trace per branch order, plus a marker for the soma root.
 *
 * Each dendrite point contributes one segment, from its parent to itself, and the segment
 * takes the point's order. A null after each segment lifts the pen, so one trace can hold
 * many separate segments.
 */
export function morphologyTraces(m: Morphology, colors: string[]): Trace[] {
  const lines: Trace[] = []
  for (let i = 1; i < m.parent.length; i++) {
    if (m.type[i] !== DENDRITE) continue
    const order = Math.min(m.branch_order[i], ORDER_CAP)
    lines[order] ??= {
      type: 'scatter3d',
      mode: 'lines',
      name: orderLabel(order),
      x: [],
      y: [],
      z: [],
      line: { color: colors[order], width: 3 },
      hovertemplate: `${orderLabel(order)}<extra></extra>`,
    }
    const p = m.parent[i]
    lines[order].x.push(m.x[p], m.x[i], null)
    lines[order].y.push(m.y[p], m.y[i], null)
    lines[order].z.push(m.z[p], m.z[i], null)
  }

  const soma: Trace = {
    type: 'scatter3d',
    mode: 'markers',
    name: 'Soma',
    x: [m.x[0]],
    y: [m.y[0]],
    z: [m.z[0]],
    marker: { color: SOMA_COLOR, size: 6 },
    hovertemplate: 'Soma<extra></extra>',
  }

  // An order with no points leaves a hole in the array; filter() skips holes.
  return [soma, ...lines.filter(Boolean)]
}

/**
 * The plot's frame: equal scale on all three axes, and inks that suit the page's background.
 *
 * While `revision` stays the same, Plotly keeps the camera where the user left it. Passing the
 * neuron's id means a redraw of the same neuron keeps the view and a new neuron resets it.
 */
export function sceneLayout(dark: boolean, revision: string) {
  const ink = dark ? '#c3c2b7' : '#52514e'
  const grid = dark ? '#3a3a38' : '#dddcd5'
  const axis = (title: string) => ({
    title: { text: title },
    color: ink,
    gridcolor: grid,
    zerolinecolor: grid,
    showbackground: false,
  })
  return {
    paper_bgcolor: 'rgba(0,0,0,0)',
    font: { color: ink },
    margin: { l: 0, r: 0, t: 32, b: 0 }, // the top strip keeps Plotly's toolbar off the legend
    showlegend: true,
    uirevision: revision,
    // 'data' gives one micrometer the same length on every axis, so the neuron keeps its true shape.
    scene: { aspectmode: 'data', xaxis: axis('x (µm)'), yaxis: axis('y (µm)'), zaxis: axis('z (µm)') },
  }
}