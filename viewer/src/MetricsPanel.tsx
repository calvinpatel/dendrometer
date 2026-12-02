import type { Neuron } from './api.ts'
import { metricRows } from './metrics.ts'

// No state and no effects: this component only turns its prop into markup.
function MetricsPanel({ neuron }: { neuron: Neuron }) {
  return (
    <dl className="metrics">
      {metricRows(neuron).map((row) => (
        <div key={row.label}>
          <dt>{row.label}</dt>
          <dd>{row.value}</dd>
        </div>
      ))}
    </dl>
  )
}

export default MetricsPanel