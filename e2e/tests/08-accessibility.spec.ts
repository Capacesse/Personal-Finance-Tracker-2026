import AxeBuilder from '@axe-core/playwright';
import { test, expect } from './fixtures';
import type { DashboardPage } from '../pages/dashboard';

/**
 * Can people who see badly, or who use a screen reader, work with the page?
 *
 * axe is a widely used tool that looks for barriers, such as pale text or a
 * button without a name. It finds only some of them, so two of these checks
 * are our own. None of them changes any data.
 */
async function barriers({ page }: DashboardPage): Promise<string[]> {
  const { violations } = await new AxeBuilder({ page })
    // Streamlit's upload box has a name, but also says that it is only decoration.
    // The button inside it works, and the app cannot change the box.
    .disableRules(['presentation-role-conflict'])
    .analyze();
  return violations.flatMap((v) => v.nodes.map((node) => `${v.id}: ${node.html.slice(0, 120)}`));
}

// On a slow computer, Streamlit is still fading things in when the page is
// complete. So these checks look again until nothing is wrong, for 15 seconds.
test.beforeEach(async ({ dashboard }) => dashboard.finished());

test('axe finds no barriers, also with the log open', async ({ dashboard }) => {
  await expect.poll(() => barriers(dashboard)).toEqual([]);
  await dashboard.openTransactionLog();
  await expect.poll(() => barriers(dashboard)).toEqual([]);
});

test('every chart says in words what it shows', async ({ page }) => {
  // Without this, a screen reader only finds loose numbers.
  const titles = [
    'Spend by Category', 'Budget vs Actual Spend', 'Category Share of Total Spend', 'Income vs Spend by Month',
    'Daily Spending', 'Top Merchants by Spend', 'Running Spend Total',
  ];
  for (const title of titles) {
    await expect(page.getByRole('figure', { name: new RegExp(`^${title}.*: .*\\d`) })).toHaveCount(1);
  }
});

for (const colorScheme of ['light', 'dark'] as const) {
  test.describe(`In ${colorScheme} mode`, () => {
    test.use({ colorScheme });

    test('all text stands out from the background', async ({ dashboard }) => {
      await expect.poll(() => dashboard.paleChartLabels()).toEqual([]);
      await expect.poll(async () => (await barriers(dashboard)).filter((b) => b.startsWith('color-contrast'))).toEqual([]);
    });
  });
}

test.describe('On a phone', () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test('axe finds no barriers', async ({ dashboard }) => {
    await expect.poll(() => barriers(dashboard)).toEqual([]);
  });
});
