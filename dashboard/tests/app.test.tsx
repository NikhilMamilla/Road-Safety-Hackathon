// Renders the app against the built sample data and checks that on-screen numbers equal the JSON.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { MemoryRouter, useLocation } from 'react-router'
import { afterEach, beforeAll, expect, it, vi } from 'vitest'
import App from '../src/app'
import { CounterfactualSite } from '../src/pages/Actions'
import { int } from '../src/format'

beforeAll(() => {
  execFileSync(process.execPath, ['scripts/build-data.mjs'], { env: { ...process.env, NM_RESULTS: '../data/sample/results' } })
  vi.stubGlobal('fetch', async (url: string) => {
    const text = readFileSync(`public${url}`, 'utf8')
    return { ok: true, status: 200, json: async () => JSON.parse(text) }
  })
  HTMLCanvasElement.prototype.getContext = () => null
})
afterEach(cleanup)

const source = () => JSON.parse(readFileSync('../data/sample/results/sites.json', 'utf8')).sites[0]
const Where = () => <output data-testid="url">{useLocation().search}</output>
const open = (path: string) => render(<MemoryRouter initialEntries={[path]}><App /><Where /></MemoryRouter>)

it('labels sample data and shows the MoRTH source on the overview', async () => {
  open('/')
  expect(await screen.findByText('SAMPLE')).toBeTruthy()
  expect(screen.getByText(/120 seconds of one site/)).toBeTruthy()
  expect(screen.getAllByText('MoRTH, Road Accidents in India 2024').length).toBeGreaterThan(0)
})

it('shows the site score exactly as the JSON has it, with replay and URL-synced filters', async () => {
  open('/sites/NDA_1_sample')
  expect((await screen.findAllByText(int(source().risk_score), {}, { timeout: 5000 })).length).toBeGreaterThan(0)
  await screen.findByRole('group', { name: 'Conflict replay' }, { timeout: 5000 })
  fireEvent.change(screen.getByLabelText(/Severity/), { target: { value: 'moderate' } })
  await waitFor(() => expect(screen.getByTestId('url').textContent).toContain('severity=moderate'))
})

it('says robustness and counterfactual results honestly', async () => {
  open('/counterfactual')
  // with or without a counterfactual.json in the sample: the notice is always there,
  // then either the empty state or the scenario table
  expect((await screen.findAllByText(/Model-based first-order estimate, not an observed effect/, {}, { timeout: 5000 })).length).toBeGreaterThan(0)
  await waitFor(() => expect(screen.queryByText(/No counterfactual run is included/) ?? screen.queryByText('Speed cap')).toBeTruthy(), { timeout: 5000 })
})

it('has a not-found state', async () => {
  open('/sites/NOPE')
  expect(await screen.findByText('No site called NOPE', {}, { timeout: 5000 })).toBeTruthy()
})

it('lays out counterfactual scenarios, marks clear intervals, rounds km/h and warns on a mismatch', () => {
  // made-up values, for layout only
  const scenario = (cap_fraction: number, footprint_scale: number, change: number, ci: [number, number]) => ({
    cap_fraction, footprint_scale, cap_kmh: cap_fraction * 41.4, change_in_cell: change, change_in_cell_ci95: ci,
    n_tracks_slowed: 1, observed_in_cell: 1, counterfactual_in_cell: 1, pct_change_in_cell: null, observed_in_zone: 1,
    counterfactual_in_zone: 1, change_in_zone: 0, change_in_zone_ci95: [0, 0] as [number, number], observed_subset: 1, counterfactual_subset: 1,
  })
  render(<MemoryRouter><CounterfactualSite name="X" run={{
    label: 'model-based', statement: 'Statement as written.', cap_definition: 'Cap definition.',
    subset_check: { full_run_in_cell: 5, subset_in_cell: 4, match: false },
    scenarios: [scenario(0.8, 1, 3, [1, 5]), scenario(0.4, 1, -2, [-6, 1])],
  }} /></MemoryRouter>)
  expect(screen.getByText('+3 (+1 to +5) *')).toBeTruthy()
  expect(screen.getByText('−2 (−6 to +1)')).toBeTruthy()
  expect(screen.getByText('80% of p85 · 33 km/h')).toBeTruthy()
  expect(screen.getByText('Statement as written.')).toBeTruthy()
  expect(screen.getByRole('alert').textContent).toContain('4 against 5')
})
