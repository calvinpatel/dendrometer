// The Sholl overlay: which sphere spacing to ask the API for, and how to draw the spheres.
// Plain data in, plain data out, like traces.ts.

import type { ShollProfile } from './api.ts'
import type { Trace } from './traces.ts'

const STEPS_UM = [10, 25, 50, 100]
const MOST_SPHERES = 5
const CIRCLE_POINTS = 48
const SPHERE_COLOR = '#888780'

/** The smallest spacing that draws at most five spheres for a neuron reaching this far from its soma. More than that hides the neuron. */
export function shollStepFor(maxDistanceUm: number): number {
  return STEPS_UM.find((step) => Math.floor(maxDistanceUm / step) <= MOST_SPHERES) ?? STEPS_UM[STEPS_UM.length - 1]
}

// The three planes a circle can lie in, as the pair of axes it goes round (0 = x, 1 = y, 2 = z).
const PLANES = [
  [0, 1],
  [0, 2],
  [1, 2],
]

/**
 * One trace per sphere. A sphere is drawn as three circles around the soma root, one in each
 * plane, with a pen lift between them. Hovering a circle gives its crossing count.
 */
export function shollTraces(profile: ShollProfile, center: [number, number, number]): Trace[] {
  return profile.radii.map((radius, i) => {
    const trace: Trace = {
      type: 'scatter3d',
      mode: 'lines',
      name: `Sholl spheres, every ${profile.step_um} µm`,
      legendgroup: 'sholl',
      showlegend: i === 0, // one legend entry for the whole set
      opacity: 0.6,
      x: [],
      y: [],
      z: [],
      line: { color: SPHERE_COLOR, width: 1.5 },
      hovertemplate: `${radius} µm sphere: ${profile.crossings[i]} ${profile.crossings[i] === 1 ? 'crossing' : 'crossings'}<extra></extra>`,
    }
    PLANES.forEach(([a, b], plane) => {
      if (plane > 0) {
        trace.x.push(null)
        trace.y.push(null)
        trace.z.push(null)
      }
      // k runs one past the end so the circle closes on its first point.
      for (let k = 0; k <= CIRCLE_POINTS; k++) {
        const angle = (2 * Math.PI * k) / CIRCLE_POINTS
        const point = [...center]
        point[a] += radius * Math.cos(angle)
        point[b] += radius * Math.sin(angle)
        trace.x.push(point[0])
        trace.y.push(point[1])
        trace.z.push(point[2])
      }
    })
    return trace
  })
}