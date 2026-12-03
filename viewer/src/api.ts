// The API's responses, typed by hand to mirror the pydantic models in api/main.py.
// TypeScript types vanish at run time: nothing here checks what the server really sent.

export type NeuronType = 'D1' | 'D2'

export interface Neuron {
  neuron_id: string
  type: NeuronType | null
  subregion: string | null
  community: string | null
  in_cohort: boolean
  total_length: number          // µm
  n_stems: number
  n_bifurcations: number
  n_tips: number
  n_branches: number
  max_branch_order: number
  max_path_distance: number      // µm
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

/** One neuron's points as parallel lists: entry i of each list describes point i. Point 0 is the soma root. */
export interface Morphology {
  neuron_id: string
  x: number[]             // µm
  y: number[]
  z: number[]
  radius: number[]        // µm
  type: number[]          // SWC type code: 1 soma, 3 dendrite
  parent: number[]        // position of each point's parent in these lists; -1 for the root
  branch_order: number[]  // 0 on a stem, one more past each bifurcation; 0 for soma points
}

/** Dendrite crossings of concentric spheres around the soma root: crossings[i] belongs to radii[i]. */
export interface ShollProfile {
  neuron_id: string
  step_um: number
  radii: number[] // µm: step, 2·step, …
  crossings: number[]
}

/** One side of a D1 vs. D2 comparison: the analysis run on the lab's values, or on Dendrometer's. */
export interface ComparisonSide {
  percent_change: number // (mean D2 − mean D1) / mean D1 × 100
  p_adjusted: number // Bonferroni-adjusted over 31 features
  significant: boolean // p_adjusted < 0.05
}

export interface MetricComparison {
  metric: string
  lab: ComparisonSide
  ours: ComparisonSide
  same_direction: boolean
  same_significance: boolean
}

/** The parts of GET /validation the viewer reads. The reports hold more than is typed here. */
export interface Validation {
  passed: boolean
  tier2: { passed: boolean; neurons: number }
  tier4a: { passed: boolean; values: number }
  tier4b: { passed: boolean; neurons: number; overall: MetricComparison[] }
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

export function fetchMorphology(neuronId: string): Promise<Morphology> {
  return getJson<Morphology>(`/neurons/${encodeURIComponent(neuronId)}/morphology`)
}

export function fetchSholl(neuronId: string, stepUm: number): Promise<ShollProfile> {
  return getJson<ShollProfile>(`/neurons/${encodeURIComponent(neuronId)}/sholl?step=${stepUm}`)
}

export function fetchValidation(): Promise<Validation> {
  return getJson<Validation>('/validation')
}