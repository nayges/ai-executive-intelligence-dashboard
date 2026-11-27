import { expect, test, type Page } from '@playwright/test'

// Core workflow on an EMPTY database: seed through the UI, explore, drill down, import, alerts, reports.
test.describe.configure({ mode: 'serial' })

async function ensureSeeded(page: Page) {
  await page.goto('/')
  const seed = page.getByTestId('seed-button')
  const cards = page.getByTestId('kpi-net_revenue')
  await expect(seed.or(cards)).toBeVisible({ timeout: 30_000 })
  if (await seed.isVisible()) {
    await seed.click()
    await expect(cards).toBeVisible({ timeout: 90_000 })
  }
}

test('demo banner, seeding through the UI and the executive overview', async ({ page }) => {
  await ensureSeeded(page)
  await expect(page.getByTestId('demo-banner')).toContainText('synthetic')
  await expect(page.getByTestId('kpi-value-net_revenue')).toHaveText(/^\$[\d,]+$/)
  await expect(page.getByTestId('recon-accuracy')).toContainText('84/84')
  await expect(page.getByTestId('latest-report')).toContainText('grounding check passed')
})

test('sales dashboard → drill-down to source rows', async ({ page }) => {
  await page.goto('/sales')
  await page.getByTestId('metric-return_rate').click()
  await expect(page.getByTestId('trend-chart')).toBeVisible()
  await page.getByTestId('series-table').getByRole('button', { name: 'Source rows' }).first().click()
  await expect(page).toHaveURL(/\/drilldown\?metric=return_rate/)
  await expect(page.getByTestId('drill-value')).toHaveText(/%$/)
  await expect(page.getByTestId('drill-rows').locator('tbody tr').first()).toBeVisible()
})

test('operations dashboard shows the injected on-time anomaly', async ({ page }) => {
  await page.goto('/operations?metric=on_time_rate')
  await expect(page.getByTestId('trend-chart')).toBeVisible()
  await expect(page.getByTestId('anomaly-dot').first()).toBeVisible()
})

test('CSV import: validation results, idempotent re-upload and visible errors', async ({ page }) => {
  const csv = [
    'order_id,order_ts,region,channel,category,units,unit_price,discount_pct,returned',
    'E2E-1,2026-11-01T10:00:00-05:00,North,online,apparel,2,40.00,0,false',
    'E2E-2,2026-11-01T23:30:00-05:00,East,retail,footwear,1,90.00,0.1,false',
    'E2E-3,2026-11-02T09:00:00Z,West,partner,equipment,1,,0,false',
  ].join('\n') + '\n'
  await page.goto('/data')
  await page.getByTestId('file-input').setInputFiles({ name: 'november-incremental.csv', mimeType: 'text/csv', buffer: Buffer.from(csv) })
  await page.getByTestId('import-button').click()
  await expect(page.getByTestId('import-result')).toContainText('Imported 3 rows: 2 accepted, 0 with warnings, 1 rejected')
  await expect(page.getByTestId('issues-table')).toContainText('missing_unit_price')
  await page.getByTestId('file-input').setInputFiles({ name: 'again.csv', mimeType: 'text/csv', buffer: Buffer.from(csv) })
  await page.getByTestId('import-button').click()
  await expect(page.getByTestId('import-result')).toContainText('already imported')
  await page.getByTestId('file-input').setInputFiles({ name: 'bad.csv', mimeType: 'text/csv', buffer: Buffer.from('order_id,units\nX,1\n') })
  await page.getByTestId('import-button').click()
  await expect(page.getByTestId('import-error')).toContainText('Missing required column')
})

test('alerts: detection quality and acknowledgement', async ({ page }) => {
  await page.goto('/alerts')
  await expect(page.getByTestId('precision')).toHaveText(/%$/)
  await expect(page.getByTestId('sweep')).toContainText('Threshold sweep')
  const row = page.getByTestId('alert-row').first()
  await row.getByTestId('ack-button').click()
  await expect(row).toContainText('Enter your name')
  await row.getByPlaceholder('Your name').fill('E2E Ops Lead')
  await row.getByTestId('ack-button').click()
  await page.locator('#status').selectOption('acknowledged')
  await expect(page.getByTestId('alert-row').first()).toContainText('acknowledged by E2E Ops Lead')
})

test('grounded report: generate, inspect citations, drill down, approve; delivery stays disabled', async ({ page }) => {
  await page.goto('/reports')
  await page.getByTestId('period-start').fill('2026-05-01')
  await page.getByTestId('period-end').fill('2026-05-31')
  await page.getByTestId('generate-button').click()
  await expect(page).toHaveURL(/\/reports\/[0-9a-f-]{36}/)
  await expect(page.getByTestId('grounding')).toContainText('Grounding check passed')
  await expect(page.getByTestId('narrator-note')).toContainText('no AI model')
  await expect(page.getByTestId('summary-body')).toContainText('On-time shipment rate')
  await page.getByTestId('approve-button').isDisabled()
  await page.locator('#approver').fill('Dana Reyes (CFO)')
  await page.getByTestId('approve-button').click()
  await expect(page.getByTestId('report-status')).toHaveText('approved')
  page.once('dialog', (d) => d.accept())
  await page.getByTestId('deliver-button').click()
  await expect(page.getByTestId('approval-error')).toContainText('REPORT_WEBHOOK_URL')
  await page.getByTestId('citation').first().click()
  await page.getByTestId('citation').nth(1).click()
  await expect(page.getByTestId('fact-panel')).toContainText('Net revenue')
  await page.getByTestId('fact-drill').click()
  await expect(page).toHaveURL(/\/drilldown\?metric=net_revenue&start=2026-05-01&end=2026-05-31/)
  await expect(page.getByTestId('drill-rows')).toBeVisible()
})

test('schedule preview and threshold validation errors are visible', async ({ page }) => {
  await page.goto('/reports')
  await page.getByTestId('cadence-monthly').click()
  await expect(page.getByTestId('delivery-status')).toContainText('Delivery disabled')
  await page.goto('/definitions')
  await page.getByTestId('def-on_time_rate').getByRole('button', { name: 'Edit thresholds' }).click()
  const ed = page.getByTestId('editor-on_time_rate')
  await ed.getByLabel(/Warn below/).fill('80')
  await ed.getByLabel('Critical below').fill('90')
  await ed.getByLabel('Changed by').fill('E2E')
  await ed.getByRole('button', { name: 'Save thresholds' }).click()
  await expect(ed.getByRole('alert')).toContainText('crit_low must be at or below warn_low')
})

test('mobile layout', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await expect(page.getByTestId('kpi-net_revenue')).toBeVisible()
  await page.getByTestId('menu-button').click()
  await page.getByRole('dialog').getByTestId('nav-alerts').click()
  await expect(page).toHaveURL(/\/alerts/)
})
