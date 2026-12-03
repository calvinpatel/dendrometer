import { afterEach, describe, expect, it, vi } from 'vitest'
import { fetchHealth, fetchNeurons, neuronsUrl, fetchMorphology, fetchSholl, fetchValidation } from './api.ts'

/** Replace the browser's `fetch` with one that always gives this answer, and return it so calls can be inspected. */
function stubFetch(status: number, body: unknown) {
  const fake = vi.fn(async () => new Response(JSON.stringify(body), { status }))
  vi.stubGlobal('fetch', fake)
  return fake
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('neuronsUrl', () => {
  it('has no query string without filters', () => {
    expect(neuronsUrl()).toBe('/neurons')
    expect(neuronsUrl({})).toBe('/neurons')
  })

  it('names each filter the way the API does', () => {
    expect(neuronsUrl({ type: 'D2', subregion: 'CPi', limit: 25, offset: 50 })).toBe(
      '/neurons?type=D2&subregion=CPi&limit=25&offset=50',
    )
  })

  it('leaves out filters that are missing or empty', () => {
    expect(neuronsUrl({ type: undefined, subregion: '', limit: 10 })).toBe('/neurons?limit=10')
  })

  it('keeps an offset of zero', () => {
    expect(neuronsUrl({ offset: 0 })).toBe('/neurons?offset=0')
  })

  it('escapes values that are not safe in a URL', () => {
    expect(neuronsUrl({ subregion: 'a&b c' })).toBe('/neurons?subregion=a%26b+c')
  })
})

describe('fetchNeurons', () => {
  it('asks for the filtered page and returns the body', async () => {
    const page = { total: 0, limit: 5, offset: 0, neurons: [] }
    const fake = stubFetch(200, page)
    await expect(fetchNeurons({ type: 'D1', limit: 5 })).resolves.toEqual(page)
    expect(fake).toHaveBeenCalledExactlyOnceWith('/neurons?type=D1&limit=5')
  })

  it('throws when the API refuses, naming the URL and the status', async () => {
    stubFetch(422, { detail: 'bad limit' })
    await expect(fetchNeurons({ limit: 0 })).rejects.toThrow('/neurons?limit=0 answered 422')
  })
})

describe('fetchHealth', () => {
  it('returns the neuron count', async () => {
    const fake = stubFetch(200, { status: 'ok', neurons: 2465 })
    await expect(fetchHealth()).resolves.toEqual({ status: 'ok', neurons: 2465 })
    expect(fake).toHaveBeenCalledExactlyOnceWith('/health')
  })
})

describe('fetchMorphology', () => {
  it('asks for one neuron by id', async () => {
    const points = { neuron_id: 'n1', x: [0], y: [0], z: [0], radius: [1], type: [1], parent: [-1], branch_order: [0] }
    const fake = stubFetch(200, points)
    await expect(fetchMorphology('n1')).resolves.toEqual(points)
    expect(fake).toHaveBeenCalledExactlyOnceWith('/neurons/n1/morphology')
  })

  it('escapes an id so it stays one path segment', async () => {
    const fake = stubFetch(404, { detail: 'no neuron' })
    await expect(fetchMorphology('my neuron/2')).rejects.toThrow('answered 404')
    expect(fake).toHaveBeenCalledExactlyOnceWith('/neurons/my%20neuron%2F2/morphology')
  })
})

describe('fetchSholl', () => {
  it('asks for one neuron at the given step', async () => {
    const profile = { neuron_id: 'n1', step_um: 25, radii: [25, 50], crossings: [4, 7] }
    const fake = stubFetch(200, profile)
    await expect(fetchSholl('n1', 25)).resolves.toEqual(profile)
    expect(fake).toHaveBeenCalledExactlyOnceWith('/neurons/n1/sholl?step=25')
  })
})

describe('fetchValidation', () => {
  it('asks for the validation summary', async () => {
    const report = {
      passed: true,
      tier2: { passed: true, neurons: 20 },
      tier4a: { passed: true, values: 1395 },
      tier4b: { passed: true, neurons: 1870, overall: [] },
    }
    const fake = stubFetch(200, report)
    await expect(fetchValidation()).resolves.toEqual(report)
    expect(fake).toHaveBeenCalledExactlyOnceWith('/validation')
  })
})