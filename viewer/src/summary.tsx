import { useEffect, useState } from 'react'
import { fetchValidation } from './api.ts'
import type { Validation } from './api.ts'
import { summaryRows } from './summary.ts'

/** "✓ Tier 2 passed" or "✗ Tier 2 failed", followed by what was checked. */
function Tier({ name, passed, detail }: { name: string; passed: boolean; detail: string }) {
  return (
    <li>
      {passed ? '✓' : '✗'} {name} {passed ? 'passed' : 'failed'}: {detail}
    </li>
  )
}

function Summary() {
  const [validation, setValidation] = useState<Validation | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    fetchValidation()
      .then((answer) => {
        if (!cancelled) setValidation(answer)
      })
      .catch((problem: unknown) => {
        if (!cancelled) setError(String(problem))
      })
    return () => {
      cancelled = true
    }
  }, [])

  if (error) return <p role="alert">Can't load the summary ({error}).</p>
  if (!validation) return <p>Loading…</p>

  const { tier2, tier4a, tier4b } = validation
  return (
    <section className="summary">
      <h2>D2 neurons compared with D1</h2>
      <p>
        Each row is one metric across the {tier4b.neurons.toLocaleString('en-US')} cohort neurons. A negative change means D2 neurons
        measure smaller than D1. The lab columns are the same analysis run on the lab's published values.
      </p>
      <table>
        <thead>
          <tr>
            <th>Metric</th>
            <th colSpan={2}>D2 vs. D1</th>
            <th className="number">Lab's values</th>
            <th className="number">Adjusted p</th>
            <th className="number">Lab's adjusted p</th>
            <th>Significant</th>
          </tr>
        </thead>
        <tbody>
          {summaryRows(tier4b.overall).map((row) => (
            <tr key={row.metric}>
              <td>{row.label}</td>
              <td className="bar-cell">
                {/* The bar grows left of the middle for a decrease and right of it for an increase. */}
                <div
                  className={row.bar < 0 ? 'bar smaller' : 'bar larger'}
                  style={{ width: `${Math.abs(row.bar) * 50}%`, [row.bar < 0 ? 'right' : 'left']: '50%' }}
                />
              </td>
              <td className="number">{row.ours}</td>
              <td className="number">{row.lab}</td>
              <td className="number">{row.oursP}</td>
              <td className="number">{row.labP}</td>
              <td>{row.significant}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h3>Validation</h3>
      <ul className="tiers">
        <Tier name="Tier 2" passed={tier2.passed} detail={`metrics for ${tier2.neurons.toLocaleString('en-US')} neurons against NeuroMorpho's measurements`} />
        <Tier name="Tier 4a" passed={tier4a.passed} detail={`${tier4a.values.toLocaleString('en-US')} published statistics reproduced from the lab's values`} />
        <Tier name="Tier 4b" passed={tier4b.passed} detail="direction and significance of each metric agree with the lab's" />
      </ul>
    </section>
  )
}

export default Summary