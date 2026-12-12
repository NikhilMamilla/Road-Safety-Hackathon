export interface Body { x: number; y: number; h: number; w: number; l: number; vx: number; vy: number }
type Pt = [number, number]

export function corners(b: Body): Pt[] {
  const ux = Math.cos(b.h), uy = Math.sin(b.h)
  return ([[1, 1], [1, -1], [-1, -1], [-1, 1]] as Pt[]).map(([i, j]) => [
    b.x + (i * b.l * ux) / 2 - (j * b.w * uy) / 2,
    b.y + (i * b.l * uy) / 2 + (j * b.w * ux) / 2,
  ])
}

const axes = (b: Body): Pt[] => [[Math.cos(b.h), Math.sin(b.h)], [-Math.sin(b.h), Math.cos(b.h)]]
const half = (b: Body, n: Pt) =>
  (b.l / 2) * Math.abs(n[0] * Math.cos(b.h) + n[1] * Math.sin(b.h)) + (b.w / 2) * Math.abs(-n[0] * Math.sin(b.h) + n[1] * Math.cos(b.h))

/** Exact time to contact of two translating rectangles (separating axes), Infinity if none within the horizon. */
export function ttc(a: Body, b: Body, horizon = 6): number {
  let lo = -Infinity, hi = Infinity
  for (const n of [...axes(a), ...axes(b)]) {
    const d = n[0] * (b.x - a.x) + n[1] * (b.y - a.y)
    const v = n[0] * (b.vx - a.vx) + n[1] * (b.vy - a.vy)
    const r = half(a, n) + half(b, n)
    if (Math.abs(v) < 1e-9) { if (Math.abs(d) > r) return Infinity; continue }
    const t1 = (-r - d) / v, t2 = (r - d) / v
    lo = Math.max(lo, Math.min(t1, t2))
    hi = Math.min(hi, Math.max(t1, t2))
  }
  if (lo > hi || hi < 0 || lo > horizon) return Infinity
  return Math.max(lo, 0)
}

function nearestOnSegment(p: Pt, a: Pt, b: Pt): Pt {
  const dx = b[0] - a[0], dy = b[1] - a[1]
  const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
  return [a[0] + t * dx, a[1] + t * dy]
}

/** Gap between footprints (0 when they overlap) and the unit vector from A to B at the nearest points. */
export function gap(a: Body, b: Body): { gap: number; n: Pt } {
  const centre = Math.hypot(b.x - a.x, b.y - a.y) || 1
  let best = { gap: Infinity, n: [(b.x - a.x) / centre, (b.y - a.y) / centre] as Pt }
  const separated = [...axes(a), ...axes(b)].some((n) => Math.abs(n[0] * (b.x - a.x) + n[1] * (b.y - a.y)) > half(a, n) + half(b, n))
  if (!separated) return { ...best, gap: 0 }
  const ca = corners(a), cb = corners(b)
  for (const [from, to, sign] of [[ca, cb, 1], [cb, ca, -1]] as const) {
    for (const p of from) {
      for (let i = 0; i < 4; i++) {
        const q = nearestOnSegment(p, to[i], to[(i + 1) % 4])
        const d = Math.hypot(q[0] - p[0], q[1] - p[1])
        if (d < best.gap && d > 0) best = { gap: d, n: [(sign * (q[0] - p[0])) / d, (sign * (q[1] - p[1])) / d] }
      }
    }
  }
  return best
}

/** Frame values in the browser, from 2 Hz points. An estimate, not the engine's value. */
export function estimate(a: Body, b: Body) {
  const g = gap(a, b)
  const closing = (a.vx - b.vx) * g.n[0] + (a.vy - b.vy) * g.n[1]
  const t = closing > 0.5 ? ttc(a, b) : Infinity
  return { gap: g.gap, ttc: t, drac: closing > 0.5 ? (closing * closing) / (2 * Math.max(g.gap, 0.1)) : 0 }
}

/** Position, heading and speed of a clip at time t (linear between points). */
export function stateAt(pts: [number, number, number, number][], t: number) {
  if (!pts.length || t < pts[0][0] - 1e-6 || t > pts[pts.length - 1][0] + 1e-6) return null
  let i = 0
  while (i < pts.length - 2 && pts[i + 1][0] <= t) i++
  const p = pts[i], q = pts[Math.min(i + 1, pts.length - 1)]
  const k = q[0] > p[0] ? Math.max(0, Math.min(1, (t - p[0]) / (q[0] - p[0]))) : 0
  // heading from the nearest segment that actually moved, so a stopped vehicle keeps its direction
  let h = 0
  for (let step = 0; step < pts.length; step++) {
    const j = [i - step, i + step].find((j) => j >= 0 && j + 1 < pts.length && Math.hypot(pts[j + 1][1] - pts[j][1], pts[j + 1][2] - pts[j][2]) > 0.15)
    if (j !== undefined) { h = Math.atan2(pts[j + 1][2] - pts[j][2], pts[j + 1][1] - pts[j][1]); break }
  }
  const v = (p[3] + (q[3] - p[3]) * k) / 3.6
  return { x: p[1] + (q[1] - p[1]) * k, y: p[2] + (q[2] - p[2]) * k, h, speed: v, vx: v * Math.cos(h), vy: v * Math.sin(h) }
}
