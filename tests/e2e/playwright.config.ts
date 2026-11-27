import { defineConfig, devices } from '@playwright/test'

// Starts the FastAPI backend (after applying migrations) and the Vite dev server unless already running.
// Requires PostgreSQL reachable via DATABASE_URL. Ports: API 8221, UI 5321.
const PY = process.env.PYTHON ?? 'python'
const BASE_URL = process.env.E2E_BASE_URL ?? 'http://localhost:5321'

export default defineConfig({
  testDir: '.',
  timeout: 90_000,
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: [['list'], ['json', { outputFile: 'test-results/results.json' }]],
  use: { baseURL: BASE_URL, trace: 'retain-on-failure', viewport: { width: 1440, height: 1000 } },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 1000 } } }],
  webServer: process.env.E2E_BASE_URL ? undefined : [
    {
      command: `${PY} -m app.cli migrate && ${PY} -m uvicorn app.main:app --host 127.0.0.1 --port 8221`,
      cwd: '../../backend',
      env: { RATE_LIMIT_PER_MINUTE: '5000', CORS_ORIGINS: 'http://localhost:5321' },
      url: 'http://127.0.0.1:8221/api/health',
      reuseExistingServer: !process.env.CI,
      timeout: 90_000,
    },
    {
      command: 'npm run dev -- --port 5321 --strictPort',
      cwd: '../../frontend',
      env: { API_PROXY_TARGET: 'http://127.0.0.1:8221' },
      url: 'http://localhost:5321',
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
    },
  ],
})
