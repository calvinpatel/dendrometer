import { afterEach, describe, expect, it, vi } from 'vitest'
import { cellsUrl, fetchCell, fetchCellMorphology, fetchCells, fetchCohortSummary, fetchHealth, fetchNeurons, neuronsUrl, fetchMorphology, fetchSholl, fetchValidation } from './api.ts'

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

describe('cellsUrl', () => {
  it('has no query string without filters', () => {
    expect(cellsUrl()).toBe('/microns/cells')
  })

  it('names each filter the way the API does', () => {
    expect(cellsUrl({ strategy_dendrite: 'dendrite_clean', strategy_axon: 'none', limit: 25, offset: 50 })).toBe(
      '/microns/cells?strategy_dendrite=dendrite_clean&strategy_axon=none&limit=25&offset=50',
    )
  })

  it('sends has_morphology when it is set, true or false, and leaves it out when it is not', () => {
    expect(cellsUrl({ has_morphology: true })).toBe('/microns/cells?has_morphology=true')
    expect(cellsUrl({ has_morphology: false })).toBe('/microns/cells?has_morphology=false')
    expect(cellsUrl({ has_morphology: undefined, offset: 0 })).toBe('/microns/cells?offset=0')
  })
})

describe('fetchCells', () => {
  it('asks for the filtered page and returns the body', async () => {
    const page = { total: 0, limit: 25, offset: 0, cells: [] }
    const fake = stubFetch(200, page)
    await expect(fetchCells({ strategy_axon: 'axon_interareal', limit: 25 })).resolves.toEqual(page)
    expect(fake).toHaveBeenCalledExactlyOnceWith('/microns/cells?strategy_axon=axon_interareal&limit=25')
  })

  it('throws where the server has no MICrONS results', async () => {
    stubFetch(404, { detail: 'no MICrONS results here' })
    await expect(fetchCells()).rejects.toThrow('/microns/cells answered 404')
  })
})

describe('fetchCell', () => {
  it('asks for one cell by its nucleus id', async () => {
    const cell = { nucleus_id: 588983, status: 'ok', root_id_v117: '864691135337845734' }
    const fake = stubFetch(200, cell)
    await expect(fetchCell(588983)).resolves.toEqual(cell)
    expect(fake).toHaveBeenCalledExactlyOnceWith('/microns/cells/588983')
  })

  it('keeps a root id as text, with every digit', async () => {
    stubFetch(200, { nucleus_id: 588983, root_id_v117: '864691135337845734' })
    // As a number, 864691135337845734 would come back as 864691135337845760.
    expect((await fetchCell(588983)).root_id_v117).toBe('864691135337845734')
  })
})

describe('fetchCellMorphology', () => {
  it('asks for one release of one cell', async () => {
    const points = { nucleus_id: 588983, version: 117, root_id: '864691135337845734', x: [0], y: [0], z: [0], type: [1], parent: [-1], matched: [true] }
    const fake = stubFetch(200, points)
    await expect(fetchCellMorphology(588983, 117)).resolves.toEqual(points)
    expect(fake).toHaveBeenCalledExactlyOnceWith('/microns/cells/588983/morphology?version=117')
  })

  it('throws for a cell whose skeletons are not on the server', async () => {
    stubFetch(404, { detail: 'the skeletons of nucleus 106221 are not in this image' })
    await expect(fetchCellMorphology(106221, 1926)).rejects.toThrow('/microns/cells/106221/morphology?version=1926 answered 404')
  })
})

describe('fetchCohortSummary', () => {
  it('asks for the group summaries', async () => {
    const summary = { cells: { cohort: 2167, measured: 2158, not_measured: 9, failed: 0 }, groups: [] }
    const fake = stubFetch(200, summary)
    await expect(fetchCohortSummary()).resolves.toEqual(summary)
    expect(fake).toHaveBeenCalledExactlyOnceWith('/microns/summary')
  })
})
