import { test, expect, SAMPLE } from './fixtures';

test.describe('Dashboard on first load', () => {
  test('builds demo data and loads without errors', async ({ dashboard }) => {
    // No database exists when the server starts. The app must create one
    // from the sample CSV instead of stopping at "No database found".
    await expect(dashboard.heading).toBeVisible();
    await expect(dashboard.totalTransactions).toHaveText(
      new RegExp(`${SAMPLE.totalTransactions} total transactions`),
    );
  });

  test('KPI tiles match values calculated from the sample CSV', async ({ dashboard }) => {
    await expect(dashboard.kpi('Total Spent')).toHaveText(SAMPLE.totalSpent);
    await expect(dashboard.kpi('Total Income')).toHaveText(SAMPLE.totalIncome);
    await expect(dashboard.kpi('Net Flow')).toHaveText(SAMPLE.netFlow);
    await expect(dashboard.kpi('Unique Merchants')).toHaveText(String(SAMPLE.expenseRows));
  });

  test('sample data is dated January 2025 only', async ({ dashboard }) => {
    // Regression check for the date bug: ISO dates were read day-first,
    // which spread these January transactions across twelve months.
    await expect(dashboard.selectedTags('Month(s)')).toHaveText(['2025-01']);
    await expect(dashboard.summaryCaption).toContainText('2025-01');
  });

  test('every transaction is categorised', async ({ dashboard, page }) => {
    await expect(page.getByText('All transactions are categorised.')).toBeVisible();
  });

  test('all charts render', async ({ page, dashboard }) => {
    const charts = page.getByTestId('stPlotlyChart');
    await expect(charts).toHaveCount(7);
    await expect(charts.first().locator('.main-svg').first()).toBeVisible();
  });
});

test.describe('Order of the bars', () => {
  // Amounts from the sample CSV, as the charts round them.
  test('categories go from most to least spent', async ({ dashboard }) => {
    const ranked = ['SGD 145', 'SGD 68', 'SGD 33', 'SGD 30', 'SGD 23'];
    await expect.poll(() => dashboard.barLabelsFromTop('Spend by Category')).toEqual(ranked);
  });

  test('merchants go from most to least spent', async ({ dashboard }) => {
    const ranked = ['SGD 145', 'SGD 45', 'SGD 23', 'SGD 22', 'SGD 18', 'SGD 16', 'SGD 14', 'SGD 10', 'SGD 4'];
    await expect.poll(() => dashboard.barLabelsFromTop('Top Merchants by Spend')).toEqual(ranked);
  });
});

// The checks above read the text of the page, which stays complete even when
// only half of it fits on screen. These look at what a visitor can see.
test.describe('On a small laptop screen', () => {
  test.use({ viewport: { width: 1280, height: 720 } });

  test('no figure in the top row is cut off', async ({ dashboard }) => {
    await expect(dashboard.kpi('Total Income')).toHaveText(SAMPLE.totalIncome);
    await expect.poll(() => dashboard.cutOffValues()).toEqual([]);
  });

  test('every bar label can be read', async ({ dashboard, page }) => {
    await expect(page.locator('.bartext').filter({ hasText: 'SGD 145' })).toHaveCount(2);
    await expect.poll(() => dashboard.hiddenLabels()).toEqual([]);
  });

  test('the month axis names the month', async ({ dashboard, page }) => {
    const chart = page.getByTestId('stPlotlyChart').filter({ hasText: 'Income vs Spend by Month' });
    await expect(chart.locator('.xtick')).toHaveText(['2025-01']);
  });
});

test.describe('On a phone', () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test('the sidebar does not cover the page', async ({ dashboard }) => {
    await expect(dashboard.heading).toBeInViewport();
    expect(await dashboard.sidebarCoversPage()).toBe(false);
  });
});
