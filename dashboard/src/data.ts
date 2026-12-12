import { useEffect, useState } from 'react'
import { COLS } from './cols.js'
import type { EventRow, Index, Meta } from './types'

const cache = new Map<string, Promise<unknown>>()

export function load<T>(path: string): Promise<T> {
  let p = cache.get(path)
  if (!p) {
    p = fetch(`/data/${path}`).then((r) => {
      if (!r.ok) throw new Error(`Could not load ${path} (HTTP ${r.status})`)
      return r.json()
    })
    p.catch(() => cache.delete(path))
    cache.set(path, p)
  }
  return p as Promise<T>
}

export function useData<T>(path: string | null): { data?: T; error?: string } {
  const [state, setState] = useState<{ path: string | null; data?: T; error?: string }>({ path })
  useEffect(() => {
    if (!path) return
    let live = true
    load<T>(path).then(
      (data) => live && setState({ path, data }),
      (e: Error) => live && setState({ path, error: e.message }),
    )
    return () => { live = false }
  }, [path])
  return state.path === path ? state : {}
}

export const toEvent = (row: unknown[]): EventRow => Object.fromEntries(COLS.map((c, i) => [c, row[i]])) as unknown as EventRow

/** Every site's meta file, for pages that compare sites. */
export function useMetas(index: Index) {
  const [state, set] = useState<{ metas?: { name: string; meta: Meta }[]; error?: string }>({})
  useEffect(() => {
    Promise.all(index.sites.map(async (s) => ({ name: s.site, meta: await load<Meta>(`${s.site}/meta.json`) })))
      .then((metas) => set({ metas }), (e: Error) => set({ error: e.message }))
  }, [index])
  return state
}
