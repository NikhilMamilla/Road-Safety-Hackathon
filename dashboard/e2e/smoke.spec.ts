import { expect, test } from '@playwright/test'

const PAGES = {
  overview: '/', sites: '/sites', site: '/sites/NDA_1_sample', robustness: '/robustness',
  interventions: '/interventions', counterfactual: '/counterfactual', method: '/method',
}

for (const [name, path] of Object.entries(PAGES)) {
  test(`${name} loads without console errors and fits 360 px`, async ({ page }) => {
    const errors: string[] = []
    page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
    page.on('pageerror', (e) => errors.push(e.message))
    await page.goto(path)
    await expect(page.locator('h1')).toBeVisible()
    await page.waitForLoadState('networkidle')
    await page.screenshot({ path: `e2e/screenshots/${name}.jpg`, quality: 55, type: 'jpeg' })
    await page.setViewportSize({ width: 360, height: 800 })
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
    expect(errors).toEqual([])
  })
}

test('replay repaints on theme and size, and the selected row stays in view', async ({ page }) => {
  await page.goto('/sites/NDA_1_sample')
  const canvas = page.locator('canvas')
  const pixels = () => canvas.evaluate((c: HTMLCanvasElement) => c.toDataURL())
  await expect(canvas).toBeVisible()
  const before = await pixels()
  await page.getByRole('button', { name: /Switch to dark theme/ }).click()
  await expect.poll(pixels).not.toBe(before)
  await page.setViewportSize({ width: 700, height: 800 })
  await expect.poll(() => canvas.evaluate((c: HTMLCanvasElement) => Math.abs(c.width - c.clientWidth))).toBeLessThanOrEqual(2)
  await page.getByRole('group', { name: 'Conflict replay' }).getByRole('button', { name: 'Next' }).click()
  // inside the table's own scroll box; the page itself is not meant to move
  await expect.poll(() => page.locator('.vtable').evaluate((box) => {
    const a = box.querySelector('tr.sel')?.getBoundingClientRect(), b = box.getBoundingClientRect()
    return !!a && a.top >= b.top && a.bottom <= b.bottom
  })).toBe(true)
})

test('theme toggle persists and replay plays', async ({ page }) => {
  await page.goto('/sites/NDA_1_sample')
  await page.getByRole('button', { name: /Switch to dark theme/ }).click()
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  const replay = page.getByRole('group', { name: 'Conflict replay' })
  await replay.scrollIntoViewIfNeeded()
  const clock = replay.getByText(/^t = /)
  const before = await clock.textContent()
  await replay.focus()
  await page.keyboard.press('Space')
  await expect(clock).not.toHaveText(before!)
  await page.keyboard.press('Space')
  await page.screenshot({ path: 'e2e/screenshots/replay-dark.jpg', quality: 55, type: 'jpeg' })
})
