# Dashboard: run, build, deploy

Static React + Vite + TypeScript site in `dashboard/`. No server: it reads small JSON files made from
the engine's results at build time.

## Run (sample data, no setup)

```bash
cd dashboard
npm install
npm run dev            # http://localhost:5173
```

Node 20.19+ or 22.12+. A clean clone shows data labelled **SAMPLE** (120 s of NDA_1).

## Run with the six-site results

```bash
cd dashboard
npm run build:release  # downloads the release zip, checks its SHA-256, builds
npm run preview        # http://localhost:4173
```

After that, `npm run dev` also uses the six-site results. To pick another results folder, set
`NM_RESULTS` (for example `NM_RESULTS=../results`). Order of preference: `NM_RESULTS`, then
`data/results_release/results`, then `data/sample/results`. The header badge says which is shown.
Keep `data/results_release/` out of git: add it to `.gitignore` or `.git/info/exclude`.

## Test

```bash
npm test               # unit and component tests
npm run contrast       # colour tokens against WCAG floors
npx playwright install chromium   # once
npm run e2e            # every page on sample data; screenshots in e2e/screenshots
```

On Windows, run these from a path typed with an upper-case drive letter (`C:\...`). With `c:\...`
Vitest fails with "Cannot read properties of undefined (reading 'config')".

## Deploy on Vercel

1. Import the repository.
2. Set **Root Directory** to `dashboard`, and keep "include files outside the root directory" on
   (the build reads `../data` and `../docs/failure_cases`).
3. Deploy. `vercel.json` sets the build command (`npm run build:release`), the output (`dist`) and the
   single-page fallback.

When a new results release is published, update the URL and SHA-256 in
`dashboard/scripts/fetch-release.mjs`.

## What the build produces (six sites)

| File | Size (raw) | Loaded when |
|---|---|---|
| `data/index.json` | 30 kB | first visit |
| `data/<site>/meta.json` | about 35–70 kB | site, robustness, intervention pages |
| `data/<site>/events-0..3.json` | about 65 kB each | site page |
| `data/<site>/replay-0..3.json` | up to about 510 kB each | the page of the selected event |
| whole `dist/` | about 12 MB | |

The source conflicts files (up to 40 MB each) are never shipped.

**First load:** the main JavaScript bundle is 89 kB gzipped (budget 300 kB); page chunks add under
7 kB gzipped each.

## Lighthouse (measured 11 Dec 2026, local `vite preview`, six-site build)

| Page | Mobile perf | Desktop perf | Accessibility | Best practices | SEO |
|---|---|---|---|---|---|
| Overview | 96 | 100 | 100 | 100 | 100 |
| Sites | 93 | 100 | 100 | 100 | 100 |
| Site detail (DEL3) | 95 | 100 | 100 | 100 | 100 |
| Robustness | 94 | 100 | 100 | 100 | 100 |
| Method | 96 | 100 | 100 | 100 | 100 |

Local runs vary by a few points and are not the same as the deployed site; re-run after deploying.

## Known limits

- The table holds the 2,000 most severe two-wheeler events per site, not all of them.
- Replay uses 2 Hz positions; heading is derived, and per-frame TTC/DRAC are browser estimates.
- The Counterfactual page is empty until a `counterfactual.json` is part of the results.
