// The neuron browser's filter and paging rules. They live apart from the component
// so they can be tested as plain functions, with no page to draw.

import type { NeuronFilters, NeuronPage } from './api.ts'

export const PAGE_SIZE = 25

// The subregion labels in the lab's table: the caudoputamen's three parts from rostral to caudal, then the rest by size.
export const SUBREGIONS = ['CPr', 'CPi', 'CPc', 'ACB1', 'SAMY1', 'PAL1', 'EN1', 'AST1', 'PIR1']

/** What the browser asks for when it opens: no filters, first page. */
export const FIRST_PAGE: NeuronFilters = { limit: PAGE_SIZE, offset: 0 }

/** Change a filter. Always returns to the first page, because the old offset may be past the new total. */
export function withFilter(query: NeuronFilters, change: Pick<NeuronFilters, 'type' | 'subregion'>): NeuronFilters {
  return { ...query, ...change, offset: 0 }
}

export function nextPage(query: NeuronFilters): NeuronFilters {
  return { ...query, offset: (query.offset ?? 0) + PAGE_SIZE }
}

export function previousPage(query: NeuronFilters): NeuronFilters {
  return { ...query, offset: Math.max(0, (query.offset ?? 0) - PAGE_SIZE) }
}

export function hasNext(page: NeuronPage): boolean {
  return page.offset + page.neurons.length < page.total
}

export function hasPrevious(page: NeuronPage): boolean {
  return page.offset > 0
}

/** Where this page sits in the whole list, e.g. "26–50 of 1,137". */
export function rangeLabel(page: NeuronPage): string {
  if (page.neurons.length === 0) return 'No neurons match'
  const first = page.offset + 1
  const last = page.offset + page.neurons.length
  return `${first}–${last} of ${page.total.toLocaleString('en-US')}`
}