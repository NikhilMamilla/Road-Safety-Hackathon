import { useEffect, useMemo, useRef, useState } from 'react'
import { clock, dec, label } from './format'
import { type Body, corners, estimate, stateAt } from './geometry'
import { Q } from './ui'
import type { Clip, EventRow } from './types'

const SPEEDS = [0.25, 0.5, 1, 2, 4]

export function Replay({ event, clips, onStep }: { event: EventRow; clips: [Clip, Clip]; onStep: (d: 1 | -1) => void }) {
  const [a, b] = clips
  const t0 = Math.min(a.pts[0]?.[0] ?? event.t_start, b.pts[0]?.[0] ?? event.t_start)
  const t1 = Math.max(a.pts.at(-1)?.[0] ?? event.t_end, b.pts.at(-1)?.[0] ?? event.t_end)
  const ref = useRef(event.t_at_ttc_min)
  const [t, setT] = useState(event.t_at_ttc_min)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const canvas = useRef<HTMLCanvasElement>(null)
  const seek = (v: number) => { ref.current = Math.max(t0, Math.min(t1, v)); setT(ref.current) }

  useEffect(() => {
    if (!playing) return
    let id = 0, last = performance.now()
    const tick = (now: number) => {
      const next = ref.current + ((now - last) / 1000) * speed
      last = now
      ref.current = next >= t1 ? t1 : next
      setT(ref.current)
      if (next >= t1) setPlaying(false)
      else id = requestAnimationFrame(tick)
    }
    id = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(id)
  }, [playing, speed, t1])

  // the canvas takes its colours and size from the page, so repaint when either changes
  const [, repaint] = useState(0)
  useEffect(() => {
    const again = () => repaint((n) => n + 1)
    const theme = new MutationObserver(again)
    theme.observe(document.documentElement, { attributeFilter: ['data-theme'] })
    const system = window.matchMedia?.('(prefers-color-scheme: dark)')
    system?.addEventListener('change', again)
    const size = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(again)
    if (canvas.current) size?.observe(canvas.current)
    return () => { theme.disconnect(); system?.removeEventListener('change', again); size?.disconnect() }
  }, [])

  const play = () => { if (!playing && ref.current >= t1 - 0.05) seek(t0); setPlaying(!playing) }

  // fixed zoom per event; the camera follows the pair, so the 5 m grid shows the motion
  const span = useMemo(() => {
    const apart = a.pts.flatMap((p) => {
      const q = p[0] >= event.t_start - 1 && p[0] <= event.t_end + 1 ? stateAt(b.pts, p[0]) : null
      return q ? [Math.hypot(q.x - p[1], q.y - p[2])] : []
    })
    return Math.max(18, Math.min(60, Math.max(0, ...apart) * 1.4 + 10))
  }, [a, b, event])

  const body = (clip: Clip): (Body & { speed: number }) | null => {
    const s = stateAt(clip.pts, t)
    return s ? { ...s, w: clip.w, l: clip.l } : null
  }
  const A = body(a), B = body(b)
  const est = A && B ? estimate(A, B) : null

  useEffect(() => {
    const c = canvas.current
    const g = c?.getContext('2d')
    if (!c || !g) return
    const dpr = window.devicePixelRatio || 1
    const W = c.clientWidth || 600, H = Math.round(W * 0.5)
    c.width = W * dpr
    c.height = H * dpr
    g.setTransform(dpr, 0, 0, dpr, 0, 0)
    const css = getComputedStyle(c)
    const col = (n: string) => css.getPropertyValue(n).trim()
    const k = W / span
    const seen = [A, B].filter((v) => v !== null)
    const cx = seen.length ? seen.reduce((n, v) => n + v.x, 0) / seen.length : event.x
    const cy = seen.length ? seen.reduce((n, v) => n + v.y, 0) / seen.length : event.y
    const X = (x: number) => W / 2 + (x - cx) * k
    const Y = (y: number) => H / 2 - (y - cy) * k
    const path = (pts: number[][]) => {
      g.beginPath()
      pts.forEach(([x, y], i) => (i ? g.lineTo(X(x), Y(y)) : g.moveTo(X(x), Y(y))))
    }
    g.clearRect(0, 0, W, H)
    g.strokeStyle = col('--rule')
    g.lineWidth = 1
    for (let x = Math.ceil((cx - W / 2 / k) / 5) * 5; X(x) < W; x += 5) { g.beginPath(); g.moveTo(X(x), 0); g.lineTo(X(x), H); g.stroke() }
    for (let y = Math.ceil((cy - H / 2 / k) / 5) * 5; Y(y) > 0; y += 5) { g.beginPath(); g.moveTo(0, Y(y)); g.lineTo(W, Y(y)); g.stroke() }
    for (const [clip, now, tag] of [[a, A, 'A'], [b, B, 'B']] as const) {
      const colour = clip.type === 'two_wheeler' ? col('--accent') : col('--text')
      const trail = clip.pts.filter((p) => p[0] <= t && p[0] >= t - 3).map((p) => [p[1], p[2]])
      if (now && trail.length) trail.push([now.x, now.y])
      g.strokeStyle = colour
      g.globalAlpha = 0.45
      g.lineWidth = 2
      g.setLineDash(tag === 'B' ? [5, 4] : [])
      path(trail)
      g.stroke()
      g.setLineDash([])
      g.globalAlpha = 1
      if (!now) continue
      path(corners(now))
      g.closePath()
      g.fillStyle = colour
      g.globalAlpha = clip.type !== 'two_wheeler' ? 0.2 : tag === 'A' ? 0.85 : 0.45
      g.fill()
      g.globalAlpha = 1
      g.stroke()
      // nose mark shows the direction of travel
      path([[now.x, now.y], [now.x + (Math.cos(now.h) * now.l) / 2, now.y + (Math.sin(now.h) * now.l) / 2]])
      g.stroke()
      g.fillStyle = col('--text')
      g.font = '500 11px "JetBrains Mono", monospace'
      // label on the side facing away from the other vehicle
      const other = tag === 'A' ? B : A
      const above = !other || now.y > other.y || (now.y === other.y && tag === 'A')
      const reach = Math.max(...corners(now).map((p) => Math.abs(p[1] - now.y))) * k
      g.fillText(`${tag} ${label(clip.type)}`, X(now.x) - 20, Y(now.y) + (above ? -(reach + 8) : reach + 18))
    }
    g.fillStyle = col('--text-2')
    g.font = '11px "JetBrains Mono", monospace'
    g.fillText('grid 5 m', 8, H - 8)
  })

  const keys = (e: React.KeyboardEvent) => {
    if (e.target instanceof HTMLSelectElement) return
    const k = e.key
    if (k === ' ' && !(e.target instanceof HTMLButtonElement)) play()
    else if (k === 'ArrowLeft') { setPlaying(false); seek(ref.current - 0.1) }
    else if (k === 'ArrowRight') { setPlaying(false); seek(ref.current + 0.1) }
    else if (k === '[' || k === ']') setSpeed(SPEEDS[Math.max(0, Math.min(SPEEDS.length - 1, SPEEDS.indexOf(speed) + (k === ']' ? 1 : -1)))])
    else if (k === 'j') onStep(1)
    else if (k === 'k') onStep(-1)
    else return
    e.preventDefault()
  }

  return (
    <div role="group" aria-label="Conflict replay" tabIndex={0} onKeyDown={keys}>
      <p>
        <strong>{label(event.a_type)}</strong> and <strong>{label(event.b_type)}</strong>, {label(event.conflict_type)}, {event.severity}, at {clock(event.t_at_ttc_min)} of the recording.
        {event.quality_flags.includes('footprints_overlap') && <span className="accent-text"> Default boxes overlap in this event: treat as uncertain.</span>}
        {event.quality_flags.length > 0 && <span className="small"> Flags: {event.quality_flags.map(label).join(', ')}.</span>}
      </p>
      <canvas ref={canvas} style={{ aspectRatio: '2 / 1' }} role="img" aria-label={`Top view of the two vehicles. Gap ${est ? est.gap.toFixed(1) : 'not available'} metres.`} />
      <input type="range" aria-label="Time in the clip" min={t0} max={t1} step={0.1} value={t} onChange={(e) => { setPlaying(false); seek(+e.target.value) }} />
      <div className="controls">
        <button onClick={play}>{playing ? 'Pause' : 'Play'}</button>
        <button onClick={() => { setPlaying(false); seek(event.t_at_ttc_min) }}>Closest moment</button>
        <label className="label">Speed{' '}
          <select value={speed} onChange={(e) => setSpeed(+e.target.value)}>{SPEEDS.map((s) => <option key={s} value={s}>{s}×</option>)}</select>
        </label>
        <button onClick={() => onStep(-1)}>Previous</button>
        <button onClick={() => onStep(1)}>Next</button>
        <span className="label tab">t = {clock(t)}</span>
      </div>
      <p className="label">Engine values for the whole event <Q /></p>
      <div className="readout">
        <div><span className="label">Min TTC</span><b>{dec(event.ttc_min_s)}{event.ttc_min_s !== null && ' s'}</b></div>
        <div><span className="label">PET</span><b>{dec(event.pet_s)}{event.pet_s !== null && ' s'}</b></div>
        <div><span className="label">Max DRAC</span><b>{dec(event.drac_max_ms2, 1)} <small>m/s²</small></b></div>
        <div><span className="label">Lateral clearance</span><b>{dec(event.lateral_clearance_min_m)}{event.lateral_clearance_min_m !== null && ' m'}</b></div>
      </div>
      <p className="label">This frame: browser estimate from 2 Hz positions, not the engine value</p>
      <div className="readout">
        <div><span className="label">Gap</span><b>{est ? `${est.gap.toFixed(1)} m` : '–'}</b></div>
        <div><span className="label">TTC</span><b>{est && Number.isFinite(est.ttc) ? `${est.ttc.toFixed(1)} s` : '–'}</b></div>
        <div><span className="label">DRAC</span><b>{est ? est.drac.toFixed(1) : '–'} <small>m/s²</small></b></div>
        <div><span className="label">Speed A / B</span><b>{A ? Math.round(A.speed * 3.6) : '–'} / {B ? Math.round(B.speed * 3.6) : '–'} <small>km/h</small></b></div>
      </div>
      <p className="small">Keys when the replay has focus: Space play, ← → step 0.1 s, [ ] speed, J / K next or previous conflict. Orange = two-wheeler.</p>
    </div>
  )
}
