import { test, expect, SAMPLE } from './fixtures';

// These tests change data in the shared database, so they run in order and
// the last one puts the original value back.
test.describe.configure({ mode: 'serial' });

test.describe('Editing a category in the transaction log', () => {
  test('a change that is not saved yet is kept while searching', async ({ dashboard, page }) => {
    await dashboard.openTransactionLog();
    await dashboard.pickCategory('WATSONS', 'Shopping');

    await dashboard.searchLog('netflix');
    await dashboard.expectLogRowCount(1);
    await expect(page.getByText(/1 of them not shown in this table/)).toBeVisible();

    // It was never saved, so the next test still finds the original category.
    await dashboard.searchLog('');
    await dashboard.expectLogRowCount(SAMPLE.expenseRowsWithTransfers);
    await dashboard.expectCategory('WATSONS', 'Shopping');
  });

  test('a new category is saved and survives a page reload', async ({ dashboard, page }) => {
    await dashboard.openTransactionLog();
    await dashboard.expectCategory('WATSONS', 'Health & Wellness');

    await dashboard.changeCategory('WATSONS', 'Shopping');

    // Reload to prove the change is in the database, not just on screen.
    await page.reload();
    await expect(dashboard.heading).toBeVisible();
    await dashboard.openTransactionLog();
    await dashboard.expectCategory('WATSONS', 'Shopping');
  });

  test('the new category appears in the sidebar filter', async ({ dashboard }) => {
    await expect(dashboard.selectedTags('Categories').filter({ hasText: 'Shopping' })).toHaveCount(1);
    await expect(dashboard.selectedTags('Categories').filter({ hasText: 'Health & Wellness' })).toHaveCount(0);
  });

  test('clean up: restore the original category', async ({ dashboard, page }) => {
    await dashboard.openTransactionLog();
    await dashboard.changeCategory('WATSONS', 'Health & Wellness');

    await page.reload();
    await expect(dashboard.heading).toBeVisible();
    await dashboard.openTransactionLog();
    await dashboard.expectCategory('WATSONS', 'Health & Wellness');
  });
});
