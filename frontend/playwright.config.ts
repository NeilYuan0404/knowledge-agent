import { defineConfig, devices } from '@playwright/test';
import 'dotenv/config'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

// Locally, Playwright starts its own backend (serving the built frontend) on
// this port, pointed at the fake model provider: never at a real, paid API.
const testBackendPort = 8001
const fakeProviderPort = 8765
// The browser reaches the local test backend as app.test, mapped to
// 127.0.0.1 below. Unlike localhost, that origin is not a secure context,
// just like CI's http://backend:8000, so browser APIs that need HTTPS
// (crypto.randomUUID, navigator.locks, navigator.clipboard) fail here too.
const insecureHost = 'app.test'
const baseURL =
  process.env.PLAYWRIGHT_BASE_URL ?? `http://${insecureHost}:${testBackendPort}`

/**
 * Read environment variables from file.
 * https://github.com/motdotla/dotenv
 */

/**
 * See https://playwright.dev/docs/test-configuration.
 */
export default defineConfig({
  testDir: './tests',
  /* Run tests in files in parallel */
  fullyParallel: true,
  /* Fail the build on CI if you accidentally left test.only in the source code. */
  forbidOnly: !!process.env.CI,
  /* Retry on CI only */
  retries: process.env.CI ? 2 : 0,
  /* Opt out of parallel tests on CI. */
  workers: process.env.CI ? 1 : undefined,
  /* Reporter to use. See https://playwright.dev/docs/test-reporters */
  reporter: process.env.CI ? 'blob' : 'html',
  /* Shared settings for all the projects below. See https://playwright.dev/docs/api/class-testoptions. */
  use: {
    /* Base URL to use in actions like `await page.goto('/')`. */
    baseURL,

    /* Collect trace when retrying the failed test. See https://playwright.dev/docs/trace-viewer */
    trace: 'on-first-retry',

    launchOptions: {
      args: [`--host-resolver-rules=MAP ${insecureHost} 127.0.0.1`],
    },
  },

  /* Configure projects for major browsers */
  projects: [
    { name: 'setup', testMatch: /.*\.setup\.ts/ },

    {
      name: 'chromium',
      testIgnore: /research\.spec\.ts$/,
      use: {
        ...devices['Desktop Chrome'],
        storageState: 'playwright/.auth/user.json',
      },
      dependencies: ['setup'],
    },
    {
      name: 'research',
      testMatch: /research\.spec\.ts$/,
      use: { ...devices['Desktop Chrome'] },
      // Each externally provisioned invitation is single-use.
      retries: 0,
    },

    // {
    //   name: 'firefox',
    //   use: {
    //     ...devices['Desktop Firefox'],
    //     storageState: 'playwright/.auth/user.json',
    //   },
    //   dependencies: ['setup'],
    // },

    // {
    //   name: 'webkit',
    //   use: {
    //     ...devices['Desktop Safari'],
    //     storageState: 'playwright/.auth/user.json',
    //   },
    //   dependencies: ['setup'],
    // },

    /* Test against mobile viewports. */
    // {
    //   name: 'Mobile Chrome',
    //   use: { ...devices['Pixel 5'] },
    // },
    // {
    //   name: 'Mobile Safari',
    //   use: { ...devices['iPhone 12'] },
    // },

    /* Test against branded browsers. */
    // {
    //   name: 'Microsoft Edge',
    //   use: { ...devices['Desktop Edge'], channel: 'msedge' },
    // },
    // {
    //   name: 'Google Chrome',
    //   use: { ...devices['Desktop Chrome'], channel: 'chrome' },
    // },
  ],

  /* Without PLAYWRIGHT_BASE_URL, start the fake provider and a test backend. */
  webServer: process.env.PLAYWRIGHT_BASE_URL
    ? undefined
    : [
        {
          command: `uv run python -m tests.fake_provider --port ${fakeProviderPort}`,
          cwd: '../backend',
          url: `http://127.0.0.1:${fakeProviderPort}/_fake/requests`,
          reuseExistingServer: false,
        },
        {
          command: `bun run build && cd ../backend && uv run fastapi run --port ${testBackendPort}`,
          // Checked from Node, which doesn't know app.test.
          url: `http://localhost:${testBackendPort}/api/v1/utils/health-check/`,
          reuseExistingServer: false,
          timeout: 120_000,
          env: {
            LLM_BASE_URL: `http://127.0.0.1:${fakeProviderPort}/v1`,
            EUROPE_PMC_BASE_URL: `http://127.0.0.1:${fakeProviderPort}/literature-provider`,
            LLM_API_KEY: 'fake-key',
            LLM_CHAT_MODEL: 'fake-model',
            FRONTEND_HOST: baseURL,
            RESEARCH_MATERIAL_LOCAL_DIR:
              process.env.RESEARCH_MATERIAL_LOCAL_DIR ??
              mkdtempSync(join(tmpdir(), 'research-materials-')),
          },
        },
      ],
});
