import { test, expect } from './fixtures';

test.describe('Uncategorised transactions', () => {
  test('categorising the last one keeps the log open and shows that it was saved', async ({ dashboard, page }) => {
    await dashboard.uploadStatement('unknown_merchant.csv');
    await expect(page.getByText('1 uncategorised transactions')).toBeVisible();

    // changeCategory also checks that the "saved" message appears and stays.
    // Regression check: the table above the log disappears at that moment,
    // which used to close the log and hide the message inside it.
    await dashboard.openTransactionLog();
    await dashboard.changeCategory('ZYXW TRADING', 'Shopping');

    await expect(page.getByText('All transactions are categorised.')).toBeVisible();
    await expect(dashboard.logGrid).toBeVisible();
  });
});
