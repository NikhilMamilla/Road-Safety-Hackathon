// Renders the app against the built sample data and checks that on-screen numbers equal the JSON.
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { MemoryRouter, useLocation } from 'react-router'
import { afterEach, beforeAll, expect, it, vi } from 'vitest'
import App from '../src/app'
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
  expect(await screen.findByText(/No counterfactual run is included/, {}, { timeout: 5000 })).toBeTruthy()
  expect(screen.getByText(/Model-based first-order estimate/)).toBeTruthy()
})

it('has a not-found state', async () => {
  open('/sites/NOPE')
  expect(await screen.findByText('No site called NOPE', {}, { timeout: 5000 })).toBeTruthy()
})
