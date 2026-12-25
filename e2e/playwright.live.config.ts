import { defineConfig, devices } from '@playwright/test';

/** Settings for the check on the public demo: see live/live-demo.spec.ts. */
export default defineConfig({
  testDir: './live',
  timeout: 6 * 60_000, // a sleeping demo can take a few minutes to start
  retries: 1,
  reporter: process.env.CI ? [['github'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: process.env.DEMO_URL ?? 'https://julius-finance-tracker.streamlit.app',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
});
