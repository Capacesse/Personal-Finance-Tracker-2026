import { DashboardPage } from '../pages/dashboard';
import { test, expect } from './fixtures';

test.describe('Budget editor', () => {
  test('saved budget is still there after the page is reloaded', async ({ dashboard, page }) => {
    await dashboard.expectBudget('Transport', 0);
    await dashboard.setBudget('Transport', 30);
    await dashboard.saveBudgets();
    
    // Reload to prove the change is in the database, not just on screen.
    await page.reload();
    await expect(dashboard.heading).toBeVisible();
    await dashboard.expectBudget('Transport', 30);
  });

  test('a limit typed while someone else saves is not lost', async ({ dashboard, context, page }) => {
    const someoneElse = new DashboardPage(await context.newPage());
    await someoneElse.goto();

    await dashboard.setBudget('Utilities', 150);
    await someoneElse.setBudget('Food & Drink', 400);
    await someoneElse.saveBudgets();
    await dashboard.saveBudgets();

    await page.reload();
    await expect(dashboard.heading).toBeVisible();
    await dashboard.expectBudget('Utilities', 150);
    await dashboard.expectBudget('Food & Drink', 400);
  });
});
