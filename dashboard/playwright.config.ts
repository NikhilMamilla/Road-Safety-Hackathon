import { defineConfig } from '@playwright/test'

// The smoke test runs on the sample data so it is the same on every machine.
export default defineConfig({
  testDir: 'e2e',
  use: { baseURL: 'http://localhost:4173', viewport: { width: 1280, height: 800 } },
  webServer: {
    command: 'npm run build && npm run preview -- --port 4173 --strictPort',
    url: 'http://localhost:4173',
    env: { NM_RESULTS: '../data/sample/results' },
    reuseExistingServer: false,
    timeout: 180_000,
  },
})
