import { describe, expect, it } from 'vitest'
import type { CellMorphology } from './api.ts'
import { CHANGE_COLORS, DEPTH_DOWN, overlayLabel, overlayLayout, overlayTraces } from './overlay.ts'
import { cameraFor, sceneLayout } from './traces.ts'

const COLORS = CHANGE_COLORS.light

// One small cell at both releases. Every segment is 10 µm long.
//
//   v1926:  soma ── d1 ── d2          d2 is new: 10 µm of dendrite added
//             └── a1 ── a2            a2 is new: 10 µm of axon added
//
//   v117:   soma ── d1                d1 and a1 are in both
//             │      └── x1           x1 hung from the dendrite and is gone: 10 µm of dendrite removed
//             └── a1
const V1926: CellMorphology = {
  nucleus_id: 7,
  version: 1926,
  root_id: 'new',
  x: [0, 10, 20, 0, 0],
  y: [0, 0, 0, -10, -20],
  z: [0, 0, 0, 0, 0],
  type: [1, 3, 3, 2, 2],
  parent: [-1, 0, 1, 0, 3],
  matched: [true, true, false, true, false],
}

const V117: CellMorphology = {
  nucleus_id: 7,
  version: 117,
  root_id: 'old',
  x: [0, 10, 10, 0],
  y: [0, 0, 10, -10],
  z: [0, 0, 0, 0],
  type: [1, 3, 3, 2],
  parent: [-1, 0, 1, 0],
  matched: [true, true, false, true],
}

const named = (start: string) => overlayTraces(V117, V1926, COLORS).find((trace) => trace.name.startsWith(start))

describe('overlayLabel', () => {
  it('says what a trace shows and how much of it there is', () => {
    expect(overlayLabel('added', 'axon', 24227.656)).toBe('Added axon · 24,227.7 µm')
    expect(overlayLabel('kept', 'dendrite', 10)).toBe('Kept dendrite · 10.0 µm')
  })
})

describe('overlayTraces', () => {
  it('draws the soma, then what was kept, added and removed, dendrite before axon', () => {
    expect(overlayTraces(V117, V1926, COLORS).map((trace) => trace.name)).toEqual([
      'Soma',
      'Kept dendrite · 10.0 µm',
      'Kept axon · 10.0 µm',
      'Added dendrite · 10.0 µm',
      'Added axon · 10.0 µm',
      'Removed dendrite · 10.0 µm',
    ]) // no removed axon: a trace with nothing in it is left out
  })

  it('draws each segment from the parent to the point, then lifts the pen', () => {
    expect(named('Kept dendrite')).toMatchObject({ x: [0, 10, null], y: [0, 0, null], z: [0, 0, null] })
    expect(named('Added dendrite')).toMatchObject({ x: [10, 20, null], y: [0, 0, null] })
    expect(named('Added axon')).toMatchObject({ x: [0, 0, null], y: [-10, -20, null] })
  })

  it('takes removed segments from v117 and everything else from v1926', () => {
    expect(named('Removed dendrite')).toMatchObject({ x: [10, 10, null], y: [0, 10, null] })
    // v117's own d1 and a1 are matched, so they are not drawn a second time.
    const drawn = overlayTraces(V117, V1926, COLORS).filter((trace) => trace.mode === 'lines')
    expect(drawn.reduce((segments, trace) => segments + trace.x.length / 3, 0)).toBe(5)
  })

  it('colors by what changed and draws the changes heavier', () => {
    expect(named('Kept axon')?.line).toEqual({ color: COLORS.kept, width: 2 })
    expect(named('Added axon')?.line).toEqual({ color: COLORS.added, width: 4 })
    expect(named('Removed dendrite')?.line).toEqual({ color: COLORS.removed, width: 4 })
    expect(overlayTraces(V117, V1926, CHANGE_COLORS.dark)[3].line?.color).toBe(CHANGE_COLORS.dark.added)
  })

  it('puts the soma marker on the v1926 soma', () => {
    const moved = { ...V1926, x: [500, 510, 520, 500, 500], y: [300, 300, 300, 290, 280], z: [9, 9, 9, 9, 9] }
    const [soma] = overlayTraces(V117, moved, COLORS)
    expect(soma).toMatchObject({ mode: 'markers', name: 'Soma', x: [500], y: [300], z: [9] })
  })

  it('adds up the length of each trace in three dimensions', () => {
    // The added dendrite point now sits 3 along x, 4 along y and 12 along z from its parent: 13 µm.
    const slanted = { ...V1926, x: [0, 10, 13, 0, 0], y: [0, 0, 4, -10, -20], z: [0, 0, 12, 0, 0] }
    expect(overlayTraces(V117, slanted, COLORS).map((trace) => trace.name)).toContain('Added dendrite · 13.0 µm')
  })

  it('shows a cell that did not change as kept and nothing else', () => {
    const same = { ...V1926, matched: V1926.matched.map(() => true) }
    expect(overlayTraces({ ...same, version: 117 }, same, COLORS).map((trace) => trace.name)).toEqual([
      'Soma',
      'Kept dendrite · 20.0 µm',
      'Kept axon · 20.0 µm',
    ])
  })

  it('keeps the same order whatever order the points come in', () => {
    // The axon points first, then the dendrite ones.
    const reordered: CellMorphology = {
      ...V1926,
      x: [0, 0, 0, 10, 20],
      y: [0, -10, -20, 0, 0],
      type: [1, 2, 2, 3, 3],
      parent: [-1, 0, 1, 0, 3],
      matched: [true, true, false, true, false],
    }
    const names = overlayTraces(V117, reordered, COLORS).map((trace) => trace.name)
    expect(names.slice(1, 5)).toEqual(['Kept dendrite · 10.0 µm', 'Kept axon · 10.0 µm', 'Added dendrite · 10.0 µm', 'Added axon · 10.0 µm'])
  })
})

describe('DEPTH_DOWN', () => {
  it('puts small y at the top of the screen', () => {
    expect(DEPTH_DOWN).toMatchObject({ up: { x: 0, y: -1, z: 0 } })
  })
})

describe('overlayLayout', () => {
  it("is v1's frame with the legend along the top", () => {
    const layout = overlayLayout(true, 588983)
    const { legend, margin, ...rest } = layout
    const { margin: v1Margin, ...v1 } = sceneLayout(true, '588983', DEPTH_DOWN)
    expect(rest).toEqual(v1)
    expect(legend).toEqual({ orientation: 'h', x: 0, y: 1, yanchor: 'bottom' })
    expect(margin).toEqual({ ...v1Margin, t: 64 }) // room for the legend above the plot
  })

  it('opens a cell from the default view and keeps the camera for the same cell', () => {
    expect(overlayLayout(false, 7).scene.camera).toBe(DEPTH_DOWN)
    const turned = { eye: { x: 1, y: 1, z: 1 } }
    const drawn = overlayLayout(false, 7, turned)
    expect(overlayLayout(false, 7, cameraFor(drawn, '7')).scene.camera).toBe(turned)
    expect(overlayLayout(false, 8, cameraFor(drawn, '8')).scene.camera).toBe(DEPTH_DOWN) // another cell starts over
  })
})
