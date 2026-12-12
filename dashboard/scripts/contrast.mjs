// Fails if any token pair drops below WCAG: 4.5:1 for text, 3:1 for large text and graphics.
import { readFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'

const lum = (hex) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
export const ratio = (a, b) => {
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

// [foreground token, minimum ratio]; each is checked on --bg and --surface (--accent only on --bg: never a mark on panels)
export const PAIRS = [['text', 4.5], ['text-2', 4.5], ['accent-text', 4.5], ['muted', 3], ['accent', 3], ['serious', 3], ['moderate', 3]]

export function themes(css) {
  const block = (marker) => {
    const start = css.indexOf(marker)
    const body = css.slice(css.indexOf('{', start) + 1, css.indexOf('}', start))
    return Object.fromEntries([...body.matchAll(/--([\w-]+):\s*(#[0-9a-f]{6})/gi)].map((m) => [m[1], m[2]]))
  }
  return { light: block(":root[data-theme='light'] {"), dark: block("\n:root[data-theme='dark'] {"), 'system dark': block(":root:not([data-theme='light'])") }
}

export function failures(css) {
  const out = []
  for (const [name, t] of Object.entries(themes(css))) {
    for (const bg of ['bg', 'surface']) {
      for (const [fg, min] of PAIRS) {
        if (fg === 'accent' && bg === 'surface') continue
        if (!t[fg] || !t[bg]) out.push(`${name}: missing --${fg} or --${bg}`)
        else if (ratio(t[fg], t[bg]) < min) out.push(`${name}: --${fg} on --${bg} is ${ratio(t[fg], t[bg]).toFixed(2)}, needs ${min}`)
      }
    }
  }
  return out
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  const bad = failures(readFileSync(new URL('../src/styles.css', import.meta.url), 'utf8'))
  console.log(bad.length ? bad.join('\n') : 'contrast: all token pairs pass')
  process.exit(bad.length ? 1 : 0)
}
