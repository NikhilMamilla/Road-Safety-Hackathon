export const int = (n: number) => Math.round(n).toLocaleString('en-US')
export const dec = (n: number | null | undefined, d = 2) => (n === null || n === undefined ? '–' : n.toFixed(d))
export const pct = (share: number) => `${Math.round(share * 100)}%`
export const mins = (s: number) => `${Math.round(s / 60)} min`
export const clock = (s: number) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`
export const label = (s: string) => s.replaceAll('_', ' ')
export const siteName = (s: string) => s.replace('_sample', ' (sample)')
