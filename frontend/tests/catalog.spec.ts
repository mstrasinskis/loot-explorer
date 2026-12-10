import { expect, type Page, test } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import { mockEmptyConversation } from './utils/assistant-utils';
import { makeSignInSecret, storeSignIn } from './utils/account-utils';
import { makeApiItem } from './utils/item-utils';

type ApiItem = components['schemas']['Item'];
type ErrorResponse = components['schemas']['ErrorResponse'];
type ItemListResponse = components['schemas']['ItemListResponse'];

const SECRET = makeSignInSecret();
// A pixel, the kettle's photo and thumbnail
const PIXEL = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=',
  'base64',
);
const ADDED = Date.UTC(2026, 9, 1);

const kettle = makeApiItem('Electric kettle', {
  category: 'kitchen',
  functions: [{ text: 'boils water', source: 'recognition' }],
  creationTime: ADDED + 3,
  purchasePrice: 40,
  daysBetweenUses: 1,
  photoVersion: '9f2c4e1a7b3d5f6081a2b3c4d5e6f708',
});
const jacket = makeApiItem('Blue rain jacket', {
  category: 'clothing',
  notes: [
    {
      text: 'A waterproof jacket.',
      source: 'recognition',
      relatedItemId: null,
      createdAt: ADDED,
    },
  ],
  creationTime: ADDED + 2,
  purchasePrice: 120,
  daysBetweenUses: 30.44,
});
const mug = makeApiItem('Travel mug', {
  category: 'kitchen',
  creationTime: ADDED + 1,
  purchasePrice: 15,
  daysBetweenUses: 0,
});

const notFound: ErrorResponse = {
  error: { code: 'not_found', message: 'Developer text that the UI never shows.' },
  usage: null,
};

/**
 * Serve `items` as the catalog, and each of them with its pictures by their version, a pixel, or a
 * 404 for none.
 */
const mockCatalog = async (page: Page, items: ApiItem[]) => {
  const catalog: ItemListResponse = { items };
  await page.route('**/api/items', (route) => route.fulfill({ json: catalog }));
  for (const item of items) {
    await page.route(`**/api/items/${item.id}`, (route) => route.fulfill({ json: item }));
    await page.route(new RegExp(`/api/items/${item.id}/(thumbnail|photo)\\?v=`), (route) =>
      item.photoVersion === null
        ? route.fulfill({ status: 404, json: notFound })
        : route.fulfill({ contentType: 'image/png', body: PIXEL }),
    );
  }
};

const tileNames = (page: Page) => page.getByTestId('catalog-tile-name');
const tile = (page: Page, name: string) =>
  page.getByTestId('catalog-tile').filter({ hasText: name });

test.beforeEach(async ({ page }) => {
  await storeSignIn(page, SECRET);
  await mockEmptyConversation(page);
});

test('opens from the menu with every thing, newest first, named on hover', async ({
  page,
  isMobile,
}) => {
  test.skip(isMobile, 'A phone names every tile, and has no hover.');
  await mockCatalog(page, [mug, kettle, jacket]);
  await page.goto('/');

  await page.getByTestId('app-menu-button').click();
  await page.getByTestId('catalog-link').click();

  await expect(page).toHaveURL('/things');
  await expect(page.getByTestId('catalog-count')).toHaveText('3 things');
  await expect(tileNames(page)).toHaveText(['Electric kettle', 'Blue rain jacket', 'Travel mug']);
  // The desktop shows a photo's name while the pointer is on it. A thing without a photo is
  // named by its tile, and its link by the name all the same.
  const kettleName = tile(page, 'Electric kettle').getByTestId('catalog-tile-name');
  await expect(kettleName).toHaveCSS('opacity', '0');
  await tile(page, 'Electric kettle').hover();
  await expect(kettleName).toHaveCSS('opacity', '1');
  await expect(tile(page, 'Travel mug')).toHaveAccessibleName('Travel mug');
  await expect(tile(page, 'Travel mug')).toContainText('Travel mug');
});

test('names the page and the open thing in the browser tab, and the home page by the app alone', async ({
  page,
}) => {
  await mockCatalog(page, [mug, kettle]);
  await page.goto('/');
  await expect(page.getByTestId('assistant-intro')).toBeVisible();
  await expect(page).toHaveTitle('Loot Explorer');

  await page.getByTestId('app-menu-button').click();
  await page.getByTestId('catalog-link').click();
  await expect(page).toHaveTitle('Your things · Loot Explorer');

  await tile(page, 'Electric kettle').click();
  await expect(page.getByTestId('item-detail-name')).toHaveText('Electric kettle');
  await expect(page).toHaveTitle('Electric kettle · Loot Explorer');

  // Closing the thing gives the tab back to the page under it.
  await page.getByTestId('item-dialog-close').click();
  await expect(page.getByTestId('item-dialog')).toHaveCount(0);
  await expect(page).toHaveTitle('Your things · Loot Explorer');

  await page.getByTestId('catalog-back-home-link').click();
  await expect(page).toHaveTitle('Loot Explorer');
});

test('opens a thing beside the grid and pages through the things shown', async ({ page }) => {
  await mockCatalog(page, [mug, kettle, jacket]);
  await page.goto('/things?category=kitchen');
  await expect(page.getByTestId('catalog-count')).toHaveText('2 of 3 things');

  await tile(page, 'Electric kettle').click();

  const dialog = page.getByTestId('item-dialog');
  await expect(page).toHaveURL(`/things/${kettle.id}`);
  await expect(dialog.getByTestId('item-detail-name')).toHaveText('Electric kettle');
  await expect(dialog.getByTestId('item-dialog-position')).toHaveText('1 of 2');
  await expect(tile(page, 'Electric kettle')).toHaveAttribute('aria-current', 'true');
  await dialog.getByTestId('item-dialog-next').click();
  await expect(dialog.getByTestId('item-detail-name')).toHaveText('Travel mug');
  await expect(dialog.getByTestId('item-dialog-position')).toHaveText('2 of 2');

  await dialog.getByTestId('item-dialog-close').click();

  await expect(dialog).toHaveCount(0);
  await expect(page).toHaveURL('/things?category=kitchen');
  await expect(tileNames(page)).toHaveText(['Electric kettle', 'Travel mug']);
});

test('opens a thing by its URL and closes to the page', async ({ page }) => {
  await mockCatalog(page, [mug, kettle, jacket]);
  await page.goto(`/things/${jacket.id}`);

  const dialog = page.getByTestId('item-dialog');
  await expect(dialog.getByTestId('item-detail-name')).toHaveText('Blue rain jacket');
  await expect(dialog.getByTestId('item-dialog-position')).toHaveCount(0);
  await dialog.getByTestId('item-dialog-close').click();

  await expect(page).toHaveURL('/things');
  await expect(tileNames(page)).toHaveCount(3);
});

test('searches the names, the functions and the notes, and keeps the search', async ({ page }) => {
  await mockCatalog(page, [mug, kettle, jacket]);
  await page.goto('/things');
  const search = page.getByTestId('catalog-search-input');

  // The kettle's function boils water, and the jacket's note says it is waterproof.
  await search.fill('water');
  await expect(tileNames(page)).toHaveText(['Electric kettle', 'Blue rain jacket']);
  await expect(page.getByTestId('catalog-count')).toHaveText('2 of 3 things');
  // Every word of the search, anywhere in the thing's text
  await search.fill('boils water');
  await expect(tileNames(page)).toHaveText(['Electric kettle']);
  await search.fill('blue');
  await expect(tileNames(page)).toHaveText(['Blue rain jacket']);
  await expect(page).toHaveURL('/things?q=blue');

  await page.reload();

  await expect(search).toHaveValue('blue');
  await expect(tileNames(page)).toHaveText(['Blue rain jacket']);
  await search.fill('piano');
  await expect(page.getByTestId('catalog-no-match')).toContainText('No things match.');
  await page.getByTestId('catalog-show-all-button').click();
  await expect(search).toHaveValue('');
  await expect(tileNames(page)).toHaveCount(3);
  await expect(page).toHaveURL('/things');
});

test('filters by category and sorts', async ({ page }) => {
  await mockCatalog(page, [mug, kettle, jacket]);
  await page.goto('/things');

  await expect(page.getByTestId('catalog-category-all')).toHaveText('All3');
  await expect(page.getByTestId('catalog-category-all')).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByTestId('catalog-category-clothing')).toHaveText('Clothing1');
  const kitchen = page.getByTestId('catalog-category-kitchen');
  await expect(kitchen).toHaveText('Kitchen2');
  await kitchen.click();
  await expect(kitchen).toHaveAttribute('aria-pressed', 'true');
  await expect(tileNames(page)).toHaveText(['Electric kettle', 'Travel mug']);
  // The pressed category lets go.
  await kitchen.click();
  await expect(page.getByTestId('catalog-category-all')).toHaveAttribute('aria-pressed', 'true');
  await expect(tileNames(page)).toHaveCount(3);

  const sortBy = async (sort: string) => {
    await page.getByTestId('catalog-sort-button').click();
    await page.getByTestId(`catalog-sort-${sort}`).click();
    // Closed, so that the next click on the button opens the menu again
    await expect(page.getByTestId(`catalog-sort-${sort}`)).toBeHidden();
  };
  await sortBy('name');
  await expect(tileNames(page)).toHaveText(['Blue rain jacket', 'Electric kettle', 'Travel mug']);
  await expect(page).toHaveURL('/things?sort=name');
  await expect(page.getByTestId('catalog-sort-button')).toHaveAccessibleName('Sort: Name, A to Z');
  await sortBy('price');
  await expect(tileNames(page)).toHaveText(['Blue rain jacket', 'Electric kettle', 'Travel mug']);
  // A thing never used first, then the one used monthly, then the daily one
  await sortBy('least-used');
  await expect(tileNames(page)).toHaveText(['Travel mug', 'Blue rain jacket', 'Electric kettle']);
  await sortBy('newest');
  await expect(page).toHaveURL('/things');
});

test('keeps a search typed beside an open thing once it closes', async ({ page, isMobile }) => {
  test.skip(isMobile, 'A phone opens the thing as a modal sheet, with nothing beside it.');
  await mockCatalog(page, [mug, kettle, jacket]);
  await page.goto('/things');
  await tile(page, 'Electric kettle').click();
  const dialog = page.getByTestId('item-dialog');
  await expect(dialog.getByTestId('item-detail-name')).toHaveText('Electric kettle');

  await page.getByTestId('catalog-search-input').fill('mug');
  await expect(tileNames(page)).toHaveText(['Travel mug']);
  await dialog.getByTestId('item-dialog-close').click();

  await expect(dialog).toHaveCount(0);
  await expect(page).toHaveURL('/things?q=mug');
  await expect(page.getByTestId('catalog-search-input')).toHaveValue('mug');
  await expect(tileNames(page)).toHaveText(['Travel mug']);
});

test('asks for each thumbnail by its photo version, and shows the icon for one that fails', async ({
  page,
}) => {
  const lamp = makeApiItem('Desk lamp', {
    category: 'home',
    creationTime: ADDED + 4,
    photoVersion: '0a1b2c3d4e5f60718293a4b5c6d7e8f9',
  });
  await mockCatalog(page, [kettle, mug, lamp]);
  // Registered after mockCatalog, so Playwright tries it first.
  await page.route(`**/api/items/${lamp.id}/thumbnail?v=*`, (route) =>
    route.fulfill({ status: 404, json: notFound }),
  );
  const asked: string[] = [];
  page.on('request', (request) => {
    const { pathname, search } = new URL(request.url());
    if (/\/(thumbnail|photo)$/.test(pathname)) asked.push(`${pathname}${search}`);
  });

  await page.goto('/things');

  const kettlePicture = tile(page, 'Electric kettle').locator('img');
  const kettleThumbnail = `/api/items/${kettle.id}/thumbnail?v=${kettle.photoVersion}`;
  await expect(kettlePicture).toHaveAttribute('src', kettleThumbnail);
  await expect(kettlePicture).toHaveAttribute('loading', 'lazy');
  await expect
    .poll(() => kettlePicture.evaluate((image: HTMLImageElement) => image.naturalWidth))
    .toBe(1);
  // The lamp's thumbnail failed, so its tile shows its category's icon, as the mug's does.
  await expect(tile(page, 'Desk lamp').locator('img')).toHaveCount(0);
  await expect(tile(page, 'Desk lamp').locator('svg')).toBeVisible();
  await expect(tile(page, 'Travel mug').locator('svg')).toBeVisible();
  // The mug has no photo, so nothing asks for its pictures.
  expect(asked.toSorted()).toEqual(
    [kettleThumbnail, `/api/items/${lamp.id}/thumbnail?v=${lamp.photoVersion}`].toSorted(),
  );
});

test('offers to add things to an empty catalog', async ({ page }) => {
  await mockCatalog(page, []);
  await page.goto('/things');

  await expect(page.getByTestId('catalog-empty')).toHaveText(
    'Your things show here once you add them from a photo.',
  );
  await expect(page.getByTestId('catalog-count')).toHaveText('0 things');
  await expect(page.getByTestId('catalog-add-button')).toBeVisible();
  await expect(page.getByTestId('catalog-search-input')).toHaveCount(0);
});
