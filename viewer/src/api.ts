// The API's responses, typed by hand to mirror the pydantic models in api/main.py.
// TypeScript types vanish at run time: nothing here checks what the server really sent.

export type NeuronType = 'D1' | 'D2'

export interface Neuron {
  neuron_id: string
  type: NeuronType | null
  subregion: string | null
  community: string | null
  in_cohort: boolean
  total_length: number // µm
  n_stems: number
  n_bifurcations: number
  n_tips: number
  n_branches: number
  max_branch_order: number
  max_path_distance: number // µm
  max_euclidean_distance: number // µm
}

export interface NeuronPage {
  total: number // neurons matching the filters, across all pages
  limit: number
  offset: number
  neurons: Neuron[]
}

export interface Health {
  status: string
  neurons: number
}

export interface NeuronFilters {
  type?: NeuronType
  subregion?: string
  limit?: number
  offset?: number
}

/** The URL for one page of neurons. Filters that are missing or empty are left out. */
export function neuronsUrl(filters: NeuronFilters = {}): string {
  const params = new URLSearchParams()
  for (const [name, value] of Object.entries(filters)) {
    if (value !== undefined && value !== '') params.set(name, String(value))
  }
  const query = params.toString()
  return query ? `/neurons?${query}` : '/neurons'
}

/** GET a URL and read the body as JSON. `fetch` only rejects when no answer comes back, so a 404 or 500 is thrown here. */
async function getJson<T>(url: string): Promise<T> {
  const response = await fetch(url)
  if (!response.ok) throw new Error(`${url} answered ${response.status}`)
  return (await response.json()) as T
}

export function fetchHealth(): Promise<Health> {
  return getJson<Health>('/health')
}

export function fetchNeurons(filters: NeuronFilters = {}): Promise<NeuronPage> {
  return getJson<NeuronPage>(neuronsUrl(filters))
}