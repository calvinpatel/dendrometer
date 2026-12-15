import { useState } from 'react'
import type { Cell } from './api.ts'
import CellBrowser from './CellBrowser.tsx'
import CellPanel from './CellPanel.tsx'
import CohortSummary from './CohortSummary.tsx'

// The MICrONS page (SPEC_V2 §8): the cohort on the left. On the right, the cohort's summary until a cell is picked,
// then that cell at both releases.
function Proofreading() {
  const [selected, setSelected] = useState<Cell | null>(null)

  return (
    <div className="layout">
      <CellBrowser selectedId={selected?.nucleus_id ?? null} onSelect={setSelected} />
      <section className={selected ? 'detail' : 'detail summary-open'}>
        {selected && <CellPanel cell={selected} onClose={() => setSelected(null)} />}
        {/* Hidden, not removed, while a cell is open: coming back to the summary does not fetch it again. */}
        <div hidden={selected !== null}>
          <CohortSummary />
        </div>
      </section>
    </div>
  )
}

export default Proofreading
