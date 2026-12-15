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

/** One check of Tiers 5 to 7: what it looked at, how it went, and the numbers it found. */
export interface TierCheck {
  name: string
  status: 'passed' | 'failed' | 'skipped'
  detail: string
}

export interface TierReport {
  passed: boolean
  checks: TierCheck[]
}

/** The parts of GET /validation the viewer reads. The reports hold more than is typed here. */
export interface Validation {
  passed: boolean
  tier2: { passed: boolean; neurons: number }
  tier4a: { passed: boolean; values: number }
  tier4b: { passed: boolean; neurons: number; overall: MetricComparison[] }
  // Tiers 5 to 7 are there only when the server has MICrONS results.
  tier5?: TierReport
  tier6?: TierReport
  tier7?: TierReport
}

export interface NeuronFilters {
  type?: NeuronType
  subregion?: string
  limit?: number
  offset?: number
}

// --- MICrONS: the same cell at two public releases (SPEC_V2 §8) ---

export type DendriteStrategy = 'dendrite_extended' | 'dendrite_clean'
export type AxonStrategy = 'axon_partially_extended' | 'axon_fully_extended' | 'axon_interareal' | 'none'
export type Compartment = 'dendrite' | 'axon'
export type Release = 'v117' | 'v1926' // v117 is the first public release; v1926 is the reference

export interface MetricValues {
  total_length: number           // µm
  n_stems: number
  n_bifurcations: number
  n_tips: number
  n_branches: number
  max_branch_order: number
  max_path_distance: number      // µm
  max_euclidean_distance: number // µm
}

export type MetricName = keyof MetricValues

/** (v117 − v1926) / v1926 × 100 for each metric. null where the v1926 value is zero and the v117 value is not. */
export type MetricDifferences = Record<MetricName, number | null>

/** A cohort cell as GET /microns/cells lists it. The last three are null unless the cell was measured. */
export interface Cell {
  nucleus_id: number
  status: 'ok' | 'not_measured' | 'failed'
  root_id_v117: string // strings on purpose: 18 digits is more than a JavaScript number holds
  root_id_v1926: string
  same_id: boolean
  strategy_dendrite: string
  strategy_axon: string
  has_morphology: boolean // true when the server holds both skeletons, so the cell can be drawn
  points: Record<Release, number> | null
  metrics: Record<Release, Record<Compartment, MetricValues>> | null
  differences: Record<Compartment, MetricDifferences> | null
}

export interface LengthByCompartment {
  total: number // µm
  dendrite: number
  axon: number
}

export interface Issue {
  code: string
  detail: string
}

/** One cell as GET /microns/cells/{nucleus_id} answers: everything in the list, and what changed in length. */
export interface CellDetail extends Cell {
  added_um: LengthByCompartment | null
  removed_um: LengthByCompartment | null
  length_change_um: { net: number; added_minus_removed: number; gap: number } | null // net is v1926 minus v117
  issues: Record<Release, Issue[]> | null
  reason: string | null // why a cell was not measured
  error: string | null // what went wrong for a failed cell
}

/**
 * One release of a cell as parallel lists, like Morphology: entry i of each list describes point i, and point 0 is the soma.
 * Coordinates are in the dataset's own frame, so the two releases of a cell line up without shifting either.
 */
export interface CellMorphology {
  nucleus_id: number
  version: 117 | 1926
  root_id: string
  x: number[] // µm
  y: number[]
  z: number[]
  type: number[] // 1 soma, 2 axon, 3 dendrite; at v117 these are v1926's codes carried over
  parent: number[] // position of each point's parent in these lists; -1 for the soma
  matched: boolean[] // true where the other release has a point within 0.5 µm; false is removed at v117, added at v1926
}

/** The differences on one metric across one group of cells, as GET /microns/summary lists them. Differences are in percent. */
export interface GroupSummary {
  compartment: Compartment
  strategy: string
  metric: MetricName
  n_cells: number // cells with a difference
  n_undefined: number
  median: number | null // null when no cell has a difference
  q1: number | null // a quarter of the cells are below q1, and a quarter above q3
  q3: number | null
  share_zero: number | null // 0 to 1
  share_beyond_5: number | null
}

export interface CohortSummary {
  cells: { cohort: number; measured: number; not_measured: number; failed: number }
  axon_left_out: { strategy_none: number; no_axon_at_v1926: number }
  length_change_um: { added_median: number | null; removed_median: number | null; gap_median_size: number | null }
  groups: GroupSummary[]
}

export interface CellPage {
  total: number // cells matching the filters, across all pages
  limit: number
  offset: number
  cells: Cell[]
}

export interface CellFilters {
  strategy_dendrite?: DendriteStrategy
  strategy_axon?: AxonStrategy
  has_morphology?: boolean
  limit?: number
  offset?: number
}

/** A path with its filters as a query string. Filters that are missing or empty are left out. */
function withQuery(path: string, filters: object): string {
  const params = new URLSearchParams()
  for (const [name, value] of Object.entries(filters)) {
    if (value !== undefined && value !== '') params.set(name, String(value))
  }
  const query = params.toString()
  return query ? `${path}?${query}` : path
}

/** The URL for one page of neurons. Filters that are missing or empty are left out. */
export function neuronsUrl(filters: NeuronFilters = {}): string {
  return withQuery('/neurons', filters)
}

/** The URL for one page of MICrONS cells. */
export function cellsUrl(filters: CellFilters = {}): string {
  return withQuery('/microns/cells', filters)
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

export function fetchCells(filters: CellFilters = {}): Promise<CellPage> {
  return getJson<CellPage>(cellsUrl(filters))
}

export function fetchCell(nucleusId: number): Promise<CellDetail> {
  return getJson<CellDetail>(`/microns/cells/${nucleusId}`)
}

export function fetchCellMorphology(nucleusId: number, version: 117 | 1926): Promise<CellMorphology> {
  return getJson<CellMorphology>(`/microns/cells/${nucleusId}/morphology?version=${version}`)
}

export function fetchCohortSummary(): Promise<CohortSummary> {
  return getJson<CohortSummary>('/microns/summary')
}
