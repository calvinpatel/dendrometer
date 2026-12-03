import { describe, expect, it } from 'vitest'
import type { Morphology } from './api.ts'
import { ORDER_CAP, ORDER_COLORS, morphologyTraces, orderLabel, sceneLayout, cameraFor, rememberCamera } from './traces.ts'

// The asymmetric tree from tests/test_metrics.py: two stems, one of which bifurcates twice.
// Its branch orders are the ones the Python tests pin: [0, 0, 0, 1, 1, 2, 2, 0].
const ASYMMETRIC: Morphology = {
  neuron_id: 'asymmetric',
  x: [0, 10, 20, 20, 30, 30, 40, 0],
  y: [0, 0, 0, 10, 0, 10, 0, -10],
  z: [0, 0, 0, 0, 0, 0, 0, 0],
  radius: [5, 1, 1, 1, 1, 1, 1, 1],
  type: [1, 3, 3, 3, 3, 3, 3, 3],
  parent: [-1, 0, 1, 2, 2, 4, 4, 0],
  branch_order: [0, 0, 0, 1, 1, 2, 2, 0],
}

// A three-point soma with one stem on the root.
const THREE_POINT_SOMA: Morphology = {
  neuron_id: 'soma',
  x: [0, 0, 0, 10],
  y: [0, 5, -5, 0],
  z: [0, 0, 0, 0],
  radius: [5, 5, 5, 1],
  type: [1, 1, 1, 3],
  parent: [-1, 0, 0, 0],
  branch_order: [0, 0, 0, 0],
}

/** A single unbranched chain whose points are given these orders. Not a real tree: it only exercises the grouping. */
function chainWithOrders(orders: number[]): Morphology {
  const n = orders.length + 1
  const along = Array.from({ length: n }, (_, i) => i * 10)
  return {
    neuron_id: 'chain',
    x: along,
    y: along.map(() => 0),
    z: along.map(() => 0),
    radius: along.map(() => 1),
    type: [1, ...orders.map(() => 3)],
    parent: along.map((_, i) => i - 1),
    branch_order: [0, ...orders],
  }
}

const COLORS = ORDER_COLORS.light

describe('morphologyTraces', () => {
  it('draws the soma first, then one line trace per branch order', () => {
    const traces = morphologyTraces(ASYMMETRIC, COLORS)
    expect(traces.map((trace) => trace.name)).toEqual(['Soma', 'Order 0', 'Order 1', 'Order 2'])
    expect(traces.map((trace) => trace.mode)).toEqual(['markers', 'lines', 'lines', 'lines'])
  })

  it('puts the soma marker on the root', () => {
    const [soma] = morphologyTraces(ASYMMETRIC, COLORS)
    expect([soma.x, soma.y, soma.z]).toEqual([[0], [0], [0]])
  })

  it('draws each segment from the parent to the point, then lifts the pen', () => {
    const [, order0, order1, order2] = morphologyTraces(ASYMMETRIC, COLORS)
    // Order 0: root→1, 1→2, and the second stem root→7.
    expect(order0.x).toEqual([0, 10, null, 10, 20, null, 0, 0, null])
    expect(order0.y).toEqual([0, 0, null, 0, 0, null, 0, -10, null])
    // Order 1: the two daughters of point 2.
    expect(order1.x).toEqual([20, 20, null, 20, 30, null])
    expect(order1.y).toEqual([0, 10, null, 0, 0, null])
    // Order 2: the two daughters of point 4.
    expect(order2.x).toEqual([30, 30, null, 30, 40, null])
  })

  it('draws one segment for every dendrite point and none for soma points', () => {
    const traces = morphologyTraces(THREE_POINT_SOMA, COLORS)
    expect(traces.map((trace) => trace.name)).toEqual(['Soma', 'Order 0'])
    expect(traces[1].x).toEqual([0, 10, null]) // only the stem; the two side soma points add nothing

    const segments = morphologyTraces(ASYMMETRIC, COLORS)
      .slice(1)
      .reduce((sum, trace) => sum + trace.x.length / 3, 0)
    expect(segments).toBe(7) // 8 points, 7 of them dendrite
  })

  it('gives an order the same color whichever neuron it is in', () => {
    const inTree = morphologyTraces(ASYMMETRIC, COLORS).find((trace) => trace.name === 'Order 2')
    const inChain = morphologyTraces(chainWithOrders([2, 2]), COLORS).find((trace) => trace.name === 'Order 2')
    expect(inTree?.line?.color).toBe(COLORS[2])
    expect(inChain?.line?.color).toBe(COLORS[2])
  })

  it('leaves out orders the neuron does not have', () => {
    const traces = morphologyTraces(chainWithOrders([0, 3]), COLORS)
    expect(traces.map((trace) => trace.name)).toEqual(['Soma', 'Order 0', 'Order 3'])
  })

  it('folds every order past the cap into the last color', () => {
    const traces = morphologyTraces(chainWithOrders([ORDER_CAP - 1, ORDER_CAP, ORDER_CAP + 4]), COLORS)
    expect(traces.map((trace) => trace.name)).toEqual(['Soma', `Order ${ORDER_CAP - 1}`, `Order ${ORDER_CAP}+`])
    expect(traces[2].x.length).toBe(6) // two segments share the capped trace
    expect(traces[2].line?.color).toBe(COLORS[ORDER_CAP])
  })
})

describe('orderLabel', () => {
  it('marks the capped order with a plus', () => {
    expect(orderLabel(0)).toBe('Order 0')
    expect(orderLabel(ORDER_CAP)).toBe(`Order ${ORDER_CAP}+`)
    expect(orderLabel(11)).toBe(`Order ${ORDER_CAP}+`)
  })
})

describe('colors and layout', () => {
  it('has one distinct color for every order up to the cap, in both themes', () => {
    for (const ramp of [ORDER_COLORS.light, ORDER_COLORS.dark]) {
      expect(ramp).toHaveLength(ORDER_CAP + 1)
      expect(new Set(ramp).size).toBe(ORDER_CAP + 1)
    }
  })

  it('keeps one micrometer the same length on every axis', () => {
    expect(sceneLayout(false, 'n1').scene.aspectmode).toBe('data')
    expect(sceneLayout(true, 'n1').scene.aspectmode).toBe('data')
  })

  it('ties the camera to the neuron, so the same neuron keeps its view', () => {
    expect(sceneLayout(true, 'n1').uirevision).toBe('n1')
    expect(sceneLayout(true, 'n2').uirevision).toBe('n2')
  })
})

describe('the camera', () => {
  const ROTATED = { eye: { x: 1.4, y: 0.1, z: 1.6 } }

  it('is left to Plotly when none is given', () => {
    expect('camera' in sceneLayout(true, 'n1').scene).toBe(false)
  })

  it('goes into the layout when one is given', () => {
    expect(sceneLayout(true, 'n1', ROTATED).scene.camera).toBe(ROTATED)
  })

  it('is remembered from a view-change event', () => {
    const layout = sceneLayout(true, 'n1')
    rememberCamera(layout, { 'scene.camera': ROTATED })
    expect(layout.scene.camera).toBe(ROTATED)
  })

  it('is not touched by events about anything else', () => {
    const layout = sceneLayout(true, 'n1', ROTATED)
    rememberCamera(layout, { autosize: true })
    rememberCamera(layout, { 'scene.camera': undefined })
    expect(layout.scene.camera).toBe(ROTATED)
  })

  it('carries over to the next draw of the same neuron', () => {
    expect(cameraFor(sceneLayout(true, 'n1', ROTATED), 'n1')).toBe(ROTATED)
  })

  it('starts fresh for a different neuron, and on the first draw', () => {
    expect(cameraFor(sceneLayout(true, 'n1', ROTATED), 'n2')).toBeUndefined()
    expect(cameraFor(null, 'n1')).toBeUndefined()
    expect(cameraFor(sceneLayout(true, 'n1'), 'n1')).toBeUndefined()
  })
})