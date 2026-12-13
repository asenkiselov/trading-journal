import { expect, type Page, test } from '@playwright/test';
import { accessible, send, signIn } from './helpers';

// a made-up 1×1 picture
const PNG =
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAX+NlSAAAAABJRU5ErkJggg==';

const paste = (page: Page) =>
  page.evaluate((data) => {
    const bytes = Uint8Array.from(atob(data), (c) => c.charCodeAt(0));
    const clipboard = new DataTransfer();
    clipboard.items.add(new File([bytes], 'image.png', { type: 'image/png' }));
    document.body.dispatchEvent(
      new ClipboardEvent('paste', { clipboardData: clipboard, bubbles: true, cancelable: true }),
    );
  }, PNG);

const loaded = (page: Page) =>
  page
    .getByTestId('screenshot-row')
    .locator('img')
    .evaluateAll((images) => images.map((image) => (image as HTMLImageElement).naturalWidth));

test('review a trade with a lesson, mistakes and screenshots (TRD-P0-014, TRD-P1-002)', async ({
  page,
  baseURL,
}) => {
  const errors: string[] = [];
  const outside: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('request', (r) => {
    if (!r.url().startsWith(baseURL!) && !r.url().startsWith('data:')) outside.push(r.url());
  });
  const run = Date.now().toString(36).toUpperCase().slice(-6);
  const symbol = `REV${run}`;
  const tagName = `rushed ${run}`;

  await signIn(page, '/#/lists');
  await page.getByTestId('mistake-tag-add-name').fill(tagName);
  await page.getByTestId('mistake-tag-add-save').click();
  await expect(page.getByTestId('mistake-tag-list-row').filter({ hasText: tagName })).toBeVisible();
  await expect(
    page.getByTestId('exit-reason-list-row').filter({ hasText: 'stopped out' }),
  ).toBeVisible();
  await accessible(page, 'lists');

  const status = await send(page, 'POST', '/api/fills', {
    broker: 'e2e',
    account: 'E2E',
    symbol,
    side: 'buy',
    quantity: '10',
    price: '50',
    commission: '1',
    executedAt: '2024-03-04T15:00:00Z',
  });
  expect(status).toBe(201);

  await page.goto(`/#/trades?symbol=${symbol}`);
  await page.getByTestId('trade-list-open').click();
  await page.getByTestId('review-exit-reason').selectOption({ label: 'sell rule' });
  await page.getByLabel(tagName).check();
  await page.getByTestId('review-lesson').fill('made-up lesson');
  await page.getByTestId('review-save').click();
  await expect(page.getByTestId('review-unsaved')).toHaveCount(0);

  await page.getByTestId('screenshot-add').setInputFiles({
    name: 'chart.png',
    mimeType: 'image/png',
    buffer: Buffer.from(PNG, 'base64'),
  });
  await expect(page.getByTestId('screenshot-row')).toHaveCount(1);
  await paste(page);
  await expect(page.getByTestId('screenshot-row')).toHaveCount(2);

  await page.reload();
  await expect(page.getByTestId('review-lesson')).toHaveValue('made-up lesson');
  await expect(page.getByLabel(tagName)).toBeChecked();
  await expect(page.getByTestId('screenshot-row')).toHaveCount(2);
  await expect.poll(() => loaded(page)).toEqual([1, 1]);
  await accessible(page, 'detail with review');

  await page.getByTestId('screenshot-open').first().press('Enter');
  await expect(page.getByTestId('screenshot-modal').locator('img')).toBeVisible();
  await accessible(page, 'screenshot view');
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('screenshot-open').first()).toBeFocused();

  await page.getByTestId('screenshot-delete').first().click();
  await accessible(page, 'remove dialog');
  await page.getByTestId('screenshot-delete-save').click();
  await expect(page.getByTestId('screenshot-row')).toHaveCount(1);

  await page.setViewportSize({ width: 380, height: 700 });
  for (const where of [page.url(), `${baseURL}/#/lists`]) {
    await page.goto(where);
    await expect(page.locator('main h2')).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow, `sideways scroll at ${where}`).toBeLessThanOrEqual(0);
  }
  await page.goto(`/#/trades?symbol=${symbol}`);
  await expect(page.getByTestId('trade-list-row')).toContainText(tagName);

  expect(errors).toEqual([]);
  expect(outside).toEqual([]);
});
