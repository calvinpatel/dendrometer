import { describe, expect, it } from 'vitest'
import type { Neuron, NeuronPage } from './api.ts'
import { FIRST_PAGE, PAGE_SIZE, hasNext, hasPrevious, nextPage, previousPage, rangeLabel, withFilter } from './browser.ts'

/** A page as the API would send it: `count` neurons starting at `offset`, out of `total`. */
function pageOf(count: number, offset: number, total: number): NeuronPage {
  const neurons = Array.from({ length: count }, (_, i) => ({ neuron_id: `n${offset + i}` }) as Neuron)
  return { total, limit: PAGE_SIZE, offset, neurons }
}

describe('withFilter', () => {
  it('adds a filter and keeps the others', () => {
    const d2 = withFilter(FIRST_PAGE, { type: 'D2' })
    expect(d2).toEqual({ limit: PAGE_SIZE, offset: 0, type: 'D2' })
    expect(withFilter(d2, { subregion: 'CPi' })).toEqual({ limit: PAGE_SIZE, offset: 0, type: 'D2', subregion: 'CPi' })
  })

  it('goes back to the first page, because the old offset may be past the new total', () => {
    const deep = { ...FIRST_PAGE, offset: 3 * PAGE_SIZE }
    expect(withFilter(deep, { subregion: 'PIR1' }).offset).toBe(0)
  })

  it('clears a filter when given undefined', () => {
    const cleared = withFilter({ ...FIRST_PAGE, type: 'D1', subregion: 'CPr' }, { type: undefined })
    expect(cleared.type).toBeUndefined()
    expect(cleared.subregion).toBe('CPr')
  })

  it('returns a new object and leaves the old one alone', () => {
    const before = { ...FIRST_PAGE, offset: 50 }
    const after = withFilter(before, { type: 'D1' })
    expect(after).not.toBe(before)
    expect(before).toEqual({ limit: PAGE_SIZE, offset: 50 })
  })
})

describe('paging', () => {
  it('moves one page at a time and keeps the filters', () => {
    const d1 = withFilter(FIRST_PAGE, { type: 'D1' })
    const second = nextPage(d1)
    expect(second).toEqual({ limit: PAGE_SIZE, offset: PAGE_SIZE, type: 'D1' })
    expect(previousPage(second)).toEqual(d1)
  })

  it('never goes before the first page', () => {
    expect(previousPage(FIRST_PAGE).offset).toBe(0)
  })

  it('knows the first, a middle, and the last page', () => {
    const first = pageOf(25, 0, 60)
    const middle = pageOf(25, 25, 60)
    const last = pageOf(10, 50, 60)
    expect([hasPrevious(first), hasNext(first)]).toEqual([false, true])
    expect([hasPrevious(middle), hasNext(middle)]).toEqual([true, true])
    expect([hasPrevious(last), hasNext(last)]).toEqual([true, false])
  })

  it('has no next page when the last one is exactly full', () => {
    expect(hasNext(pageOf(25, 25, 50))).toBe(false)
  })

  it('has nowhere to go when everything fits on one page', () => {
    const only = pageOf(2, 0, 2)
    expect([hasPrevious(only), hasNext(only)]).toEqual([false, false])
  })
})

describe('rangeLabel', () => {
  it('counts from one, not zero', () => {
    expect(rangeLabel(pageOf(25, 0, 2465))).toBe('1–25 of 2,465')
    expect(rangeLabel(pageOf(25, 25, 1137))).toBe('26–50 of 1,137')
  })

  it('ends at the last neuron on a short page', () => {
    expect(rangeLabel(pageOf(2, 0, 2))).toBe('1–2 of 2')
    expect(rangeLabel(pageOf(12, 325, 337))).toBe('326–337 of 337')
  })

  it('says so when nothing matches', () => {
    expect(rangeLabel(pageOf(0, 0, 0))).toBe('No neurons match')
  })
})