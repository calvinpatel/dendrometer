// Turns a morphology into what Plotly draws. Plain data in, plain data out: no Plotly import,
// so this file can be tested without a browser.

import type { Morphology } from './api.ts'

const DENDRITE = 3

/** Orders at or above this share the last color. 65 of the 2,465 snapshot neurons go higher. */
export const ORDER_CAP = 7

// One blue ramp per background, order 0 nearest the background's own lightness and stepping away from it.
// Each passed the dataviz ordinal checks: one hue, even lightness steps, and at least 2:1 against the page.
export const ORDER_COLORS = {
  light: ['#84b9f3', '#72a5dd', '#6190c8', '#4f7cb2', '#3d679d', '#2b5387', '#1a3e72', '#082a5c'],
  dark: ['#1757ac', '#336cb8', '#4f82c3', '#6b97cf', '#88acdb', '#a4c1e7', '#c0d7f2', '#dcecfe'],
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

/** The plot's frame: equal scale on all three axes, and inks that suit the page's background. */
export function sceneLayout(dark: boolean) {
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
    margin: { l: 0, r: 0, t: 0, b: 0 },
    showlegend: true,
    // 'data' gives one micrometer the same length on every axis, so the neuron keeps its true shape.
    scene: { aspectmode: 'data', xaxis: axis('x (µm)'), yaxis: axis('y (µm)'), zaxis: axis('z (µm)') },
  }
}