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
    <>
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

      {/* MICrONS asks for a visible citation and a link wherever its data is shown (SPEC_V2 §3.5). */}
      <footer className="credit">
        Data: The MICrONS Consortium et al. (2025), "Functional connectomics spanning multiple areas of mouse visual cortex",{' '}
        <i>Nature</i> 640, 435–447, from <a href="https://www.microns-explorer.org">MICrONS Explorer</a> under{' '}
        <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. The skeletons shown here were converted from the replies
        of the MICrONS skeleton service.
      </footer>
    </>
  )
}

export default Proofreading
