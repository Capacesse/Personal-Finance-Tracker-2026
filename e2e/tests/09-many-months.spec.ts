import { test, expect } from './fixtures';

// Runs last: it adds three years of payments, one per month.
test('with three years of statements, the names of the months can still be read', async ({ dashboard, page }) => {
  await dashboard.uploadStatement('three_years.csv');
  await expect(page.getByText('36 new transactions added. (0 duplicates skipped)')).toBeVisible();

  const chart = page.getByTestId('stPlotlyChart').filter({ hasText: 'Income vs Spend by Month' });
  await expect.poll(() => chart.locator('.xtick').count()).toBeGreaterThan(3);

  // Regression check: the names used to stand upright and reach into the legend.
  await expect.poll(() => dashboard.collidingMonths('Income vs Spend by Month')).toEqual([]);
});
