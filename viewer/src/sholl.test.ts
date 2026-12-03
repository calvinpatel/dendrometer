import { describe, expect, it } from 'vitest'
import type { ShollProfile } from './api.ts'
import { shollStepFor, shollTraces } from './sholl.ts'

const PROFILE: ShollProfile = { neuron_id: 'n1', step_um: 25, radii: [25, 50, 75], crossings: [4, 9, 2] }

/** Split a trace's coordinates at the pen lifts, giving one list of [x, y, z] points per circle. */
function circlesOf(trace: { x: (number | null)[]; y: (number | null)[]; z: (number | null)[] }): number[][][] {
  const circles: number[][][] = [[]]
  trace.x.forEach((x, i) => {
    if (x === null) circles.push([])
    else circles[circles.length - 1].push([x, trace.y[i] as number, trace.z[i] as number])
  })
  return circles
}

describe('shollStepFor', () => {
  it('picks the smallest spacing that draws at most five spheres', () => {
    expect(shollStepFor(49)).toBe(10) // 4 spheres
    expect(shollStepFor(59.9)).toBe(10) // 5 spheres
    expect(shollStepFor(60)).toBe(25) // 6 at 10 µm is one too many
    expect(shollStepFor(147.5)).toBe(25) // 5 spheres
    expect(shollStepFor(150)).toBe(50)
    expect(shollStepFor(299)).toBe(50)
    expect(shollStepFor(300)).toBe(100)
  })

  it('falls back to the widest spacing for a neuron larger than any expected', () => {
    expect(shollStepFor(5000)).toBe(100)
  })
})

describe('shollTraces', () => {
  it('draws one trace per sphere', () => {
    expect(shollTraces(PROFILE, [0, 0, 0])).toHaveLength(3)
    expect(shollTraces({ ...PROFILE, radii: [], crossings: [] }, [0, 0, 0])).toEqual([])
  })

  it('draws each sphere as three closed circles', () => {
    for (const trace of shollTraces(PROFILE, [0, 0, 0])) {
      const circles = circlesOf(trace)
      expect(circles).toHaveLength(3)
      for (const circle of circles) {
        const first = circle[0]
        const last = circle[circle.length - 1]
        last.forEach((value, axis) => expect(value).toBeCloseTo(first[axis]))
      }
    }
  })

  it('keeps every point exactly one radius from the center, wherever the center is', () => {
    const center: [number, number, number] = [3, -4, 12]
    shollTraces(PROFILE, center).forEach((trace, i) => {
      for (const circle of circlesOf(trace)) {
        for (const [x, y, z] of circle) {
          expect(Math.hypot(x - center[0], y - center[1], z - center[2])).toBeCloseTo(PROFILE.radii[i])
        }
      }
    })
  })

  it('lays the three circles in three different planes', () => {
    const [sphere] = shollTraces(PROFILE, [3, -4, 12])
    const [xy, xz, yz] = circlesOf(sphere)
    expect(new Set(xy.map((point) => point[2]))).toEqual(new Set([12])) // z fixed
    expect(new Set(xz.map((point) => point[1]))).toEqual(new Set([-4])) // y fixed
    expect(new Set(yz.map((point) => point[0]))).toEqual(new Set([3])) // x fixed
  })

  it('names the radius and its crossing count on hover', () => {
    const hovers = shollTraces(PROFILE, [0, 0, 0]).map((trace) => trace.hovertemplate)
    expect(hovers[0]).toContain('25 µm sphere: 4 crossings')
    expect(hovers[1]).toContain('50 µm sphere: 9 crossings')
    expect(hovers[2]).toContain('75 µm sphere: 2 crossings')
  })

  it('says "1 crossing", not "1 crossings"', () => {
    const [only] = shollTraces({ ...PROFILE, radii: [150], crossings: [1] }, [0, 0, 0])
    expect(only.hovertemplate).toContain('150 µm sphere: 1 crossing<')
  })

  it('gives the whole set one legend entry that names the spacing', () => {
    const traces = shollTraces(PROFILE, [0, 0, 0])
    expect(traces.map((trace) => trace.showlegend)).toEqual([true, false, false])
    expect(new Set(traces.map((trace) => trace.legendgroup)).size).toBe(1)
    expect(traces[0].name).toBe('Sholl spheres, every 25 µm')
  })
})