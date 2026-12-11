// For hosted builds: fetch the published six-site results (git-ignored) and verify the checksum.
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, writeFileSync } from 'node:fs'
import { dirname, join, normalize } from 'node:path'
import { fileURLToPath } from 'node:url'
import { unzipSync } from 'fflate'

const URL_ = 'https://github.com/NikhilMamilla/Road-Safety-Hackathon/releases/download/results-v1/nearmiss-results-v1.zip'
const SHA256 = '3a81baea23f122e283a09fd0cef57c748c92ef89bff8a1b4033d5ab30efbad3b'
const dest = join(dirname(fileURLToPath(import.meta.url)), '../../data/results_release')

if (!existsSync(join(dest, 'results/sites.json'))) {
  const res = await fetch(URL_)
  if (!res.ok) throw new Error(`download failed: HTTP ${res.status}`)
  const buf = Buffer.from(await res.arrayBuffer())
  const got = createHash('sha256').update(buf).digest('hex')
  if (got !== SHA256) throw new Error(`checksum mismatch: ${got}`)
  for (const [name, bytes] of Object.entries(unzipSync(buf))) {
    if (name.endsWith('/')) continue
    const rel = normalize(name)
    if (rel.startsWith('..') || /^([a-z]:|[\\/])/i.test(rel)) throw new Error(`unsafe path in zip: ${name}`)
    mkdirSync(dirname(join(dest, rel)), { recursive: true })
    writeFileSync(join(dest, rel), bytes)
  }
  console.log('release results downloaded')
}
