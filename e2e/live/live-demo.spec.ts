import { test, expect } from '@playwright/test';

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
  // Visitors can upload files to the demo, so only the form of the total is known.
  const total = app.getByTestId('stMetricValue').filter({ hasText: /^SGD [\d,]+\.\d\d$/ }).first();

  await expect(async () => {
    if (await wakeUp.isVisible()) await wakeUp.click();
    await expect(total).toBeVisible({ timeout: 10_000 });
  }).toPass({ timeout: 5 * 60_000 });

  // Streamlit shows an uncaught Python error in a red box.
  await expect(app.getByTestId('stException')).toHaveCount(0);
});
