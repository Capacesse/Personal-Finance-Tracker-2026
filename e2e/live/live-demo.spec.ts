import { test, expect } from '@playwright/test';
import { SAMPLE } from '../tests/fixtures';

/**
 * Opens the public demo the way a visitor would. Run every six hours by
 * .github/workflows/live-demo.yml.
 *
 * Streamlit puts a free app to sleep after 12 hours without visitors, and the
 * next person sees a wake-up button instead of the dashboard. This visit keeps
 * the demo awake, and fails if the demo is broken.
 */
test('the public demo shows the dashboard', async ({ page }) => {
  await page.goto('/');

  const wakeUp = page.getByRole('button', { name: /get this app back up/ });
  const app = page.frameLocator('iframe[title="streamlitApp"]');
  // Every visitor starts with an untouched copy of the sample data.
  const total = app.getByTestId('stMetric').filter({ hasText: 'Total Spent' }).getByTestId('stMetricValue');

  await expect(async () => {
    if (await wakeUp.isVisible()) await wakeUp.click();
    await expect(total).toHaveText(SAMPLE.totalSpent, { timeout: 10_000 });
  }).toPass({ timeout: 5 * 60_000 });

  // Without the setting PUBLIC_DEMO, all visitors would share one database.
  await expect(app.getByText(/You have your own copy/)).toBeVisible();

  // Streamlit shows an uncaught Python error in a red box.
  await expect(app.getByTestId('stException')).toHaveCount(0);
});
