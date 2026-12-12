import { useEffect, useRef, useState } from 'react'
import { clock, dec, label } from './format'
import type { EventRow } from './types'

const ROW = 34, VIEW = 440, OVER = 6
const SEV = { serious: 0, moderate: 1, minor: 2 }
export type SortKey = 'severity' | 'conflict_type' | 'b_type' | 't_start' | 'ttc_min_s' | 'pet_s' | 'drac_max_ms2' | 'lateral_clearance_min_m'
const HEAD: [SortKey, string, boolean][] = [
  ['severity', 'Severity', false], ['conflict_type', 'Type', false], ['b_type', 'Other road user', false], ['t_start', 'Time', true],
  ['ttc_min_s', 'TTC s', true], ['pet_s', 'PET s', true], ['drac_max_ms2', 'DRAC', true], ['lateral_clearance_min_m', 'Clear. m', true],
]

/** Nulls always sort last, whichever direction. */
export function sortRows<T extends EventRow>(rows: T[], key: SortKey, dir: 1 | -1): T[] {
  const val = (e: EventRow) => (key === 'severity' ? SEV[e.severity] : e[key])
  return [...rows].sort((a, b) => {
    const x = val(a), y = val(b)
    if (x === y) return 0
    if (x === null) return 1
    if (y === null) return -1
    return x < y ? -dir : dir
  })
}

export function ConflictTable({ rows, selected, onSelect, sort, dir, onSort }: {
  rows: EventRow[]; selected: string | null; onSelect: (id: string) => void
  sort: SortKey | null; dir: 1 | -1; onSort: (k: SortKey) => void
}) {
  const [top, setTop] = useState(0)
  const box = useRef<HTMLDivElement>(null)
  const at = rows.findIndex((e) => e.conflict_id === selected)
  // keep the selected row in view; moves only the table, never the page
  useEffect(() => {
    const el = box.current
    if (!el || at < 0) return
    const y = at * ROW
    if (y < el.scrollTop || y + ROW * 2 > el.scrollTop + VIEW) el.scrollTop = Math.max(0, y - VIEW / 3)
  }, [selected, at])
  const first = Math.max(0, Math.min(Math.floor(top / ROW) - OVER, rows.length - 1))
  const slice = rows.slice(first, first + Math.ceil(VIEW / ROW) + OVER * 2)
  const spacer = (h: number) => <tr aria-hidden="true"><td colSpan={9} style={{ height: h, border: 0, padding: 0 }} /></tr>
  return (
    <div ref={box} className="vtable" onScroll={(e) => setTop(e.currentTarget.scrollTop)} tabIndex={0} role="region" aria-label="Conflict table">
      <table aria-rowcount={rows.length + 1}>
        <thead>
          <tr>
            {HEAD.map(([k, name, right]) => (
              <th key={k} className={right ? 'r' : ''} aria-sort={sort === k ? (dir === 1 ? 'ascending' : 'descending') : 'none'}>
                <button className="link" onClick={() => onSort(k)}>{name}{sort === k ? (dir === 1 ? ' ↑' : ' ↓') : ''}</button>
              </th>
            ))}
            <th>Replay</th>
          </tr>
        </thead>
        <tbody>
          {first > 0 && spacer(first * ROW)}
          {slice.map((e, i) => (
            <tr key={e.conflict_id} className={selected === e.conflict_id ? 'sel' : ''} aria-rowindex={first + i + 2}>
              <td><span className={`sev ${e.severity}`} aria-hidden="true" />{e.severity}</td>
              <td>{label(e.conflict_type)}</td>
              <td>{label(e.b_type)}</td>
              <td className="r">{clock(e.t_start)}</td>
              <td className="r">{dec(e.ttc_min_s)}</td>
              <td className="r">{dec(e.pet_s)}</td>
              <td className="r">{dec(e.drac_max_ms2, 1)}</td>
              <td className="r">{dec(e.lateral_clearance_min_m)}</td>
              <td><button aria-label={`Replay conflict ${e.conflict_id}`} aria-pressed={selected === e.conflict_id} onClick={() => onSelect(e.conflict_id)}>View</button></td>
            </tr>
          ))}
          {spacer(Math.max(0, rows.length - first - slice.length) * ROW)}
        </tbody>
      </table>
    </div>
  )
}
