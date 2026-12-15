import { useState } from 'react'
import type { Cell } from './api.ts'
import CellBrowser from './CellBrowser.tsx'
import CellPanel from './CellPanel.tsx'

// The MICrONS page (SPEC_V2 §8): the cohort on the left, the selected cell at both releases on the right.
function Proofreading() {
  const [selected, setSelected] = useState<Cell | null>(null)

  return (
    <div className="layout">
      <CellBrowser selectedId={selected?.nucleus_id ?? null} onSelect={setSelected} />
      <section className="detail">{selected ? <CellPanel cell={selected} /> : <p>Pick a cell from the list.</p>}</section>
    </div>
  )
}

export default Proofreading
