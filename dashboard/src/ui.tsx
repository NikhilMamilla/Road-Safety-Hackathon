import type { ReactNode } from 'react'
import { Link } from 'react-router'

export function Stat({ value, caption, source, small, accent }: { value: ReactNode; caption: ReactNode; source?: string; small?: boolean; accent?: boolean }) {
  return (
    <div className={small ? 'stat sm' : 'stat'}>
      <span className={accent ? 'num accent' : 'num'}>{value}</span>
      <p>{caption}</p>
      {source && <p className="label">{source}</p>}
    </div>
  )
}

export function Fig({ label, children }: { label: string; children: ReactNode }) {
  return (
    <figure className="fig">
      <figcaption className="label">{label}</figcaption>
      {children}
    </figure>
  )
}

/** Marks a value that depends on class-default vehicle boxes. */
export const Q = () => (
  <Link className="q" to="/method#limitations" aria-label="Depends on default vehicle box sizes: see limitations" title="Depends on class-default vehicle boxes">?</Link>
)

export function Status({ error }: { error?: string }) {
  return error
    ? <p role="alert" className="notice">{error}. Run <code>npm run data</code> in <code>dashboard/</code> and reload.</p>
    : <p role="status" className="label">Loading data…</p>
}

export const Empty = ({ children }: { children: ReactNode }) => <p className="notice">{children}</p>
