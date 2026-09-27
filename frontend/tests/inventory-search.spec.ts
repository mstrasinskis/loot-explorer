import { randomUUID } from 'node:crypto';
import { expect, type Page, type Request, test } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import { makeToken, storeAccountToken } from './utils/account-utils';
import { makeApiItem } from './utils/item-utils';

type CatalogQuery = components['schemas']['CatalogQuery'];
type ErrorResponse = components['schemas']['ErrorResponse'];
type ItemListResponse = components['schemas']['ItemListResponse'];
type SearchResponse = components['schemas']['SearchResponse'];

const TOKEN = makeToken();
const DENIM_JACKET = makeApiItem('Denim jacket', { category: 'clothing', color: 'blue' });
const KINDLE = makeApiItem('Kindle Paperwhite', { category: 'electronics' });
const RAIN_JACKET = makeApiItem('Rain jacket', { category: 'clothing', color: 'blue' });
const WOOL_SCARF = makeApiItem('Wool scarf', { category: 'clothing', color: 'red' });
const NO_FILTERS: CatalogQuery = {
  names: [],
  categories: [],
  colors: [],
  container: null,
  similarTo: null,
  text: '',
};

test.beforeEach(async ({ page }) => {
  await storeAccountToken(page, TOKEN);
  const catalog: ItemListResponse = { items: [DENIM_JACKET, KINDLE, RAIN_JACKET, WOOL_SCARF] };
  await page.route('**/api/items', (route) => route.fulfill({ json: catalog }));
});

/** Answer every search with `response`, and collect the requests. */
const mockSearch = async (page: Page, response: SearchResponse): Promise<Request[]> => {
  const requests: Request[] = [];
  await page.route('**/api/search', (route) => {
    requests.push(route.request());
    return route.fulfill({ json: response });
  });
  return requests;
};

const searchFor = async (page: Page, query: string): Promise<void> => {
  await page.getByTestId('item-search-input').fill(query);
  await page.getByTestId('item-search-submit').click();
};

// The names of the item cards, in their order on the screen
const cardNames = (page: Page) => page.getByTestId(/^item-name-/);

test('shows the results in rank order with the filters the search applied', async ({ page }) => {
  const requests = await mockSearch(page, {
    // The second ID is an item deleted since the list loaded.
    itemIds: [RAIN_JACKET.id, randomUUID(), DENIM_JACKET.id],
    query: { ...NO_FILTERS, categories: ['clothing'], colors: ['blue'], text: 'jacket for rain' },
  });
  await page.goto('/inventory');
  await expect(cardNames(page)).toHaveCount(4);
  await expect(page.getByTestId('item-search-submit')).toBeDisabled();

  await searchFor(page, '  a blue jacket for rain  ');

  await expect(cardNames(page)).toHaveText(['Rain jacket', 'Denim jacket']);
  await expect(page.getByTestId('item-search-summary')).toHaveText('2 results · Clothing · blue');
  await expect(page.getByTestId('item-count-display')).toBeHidden();
  await expect(page).toHaveURL(/\/inventory$/);
  expect(requests).toHaveLength(1);
  expect(requests[0].method()).toBe('POST');
  expect(requests[0].postDataJSON()).toEqual({ query: 'a blue jacket for rain' });
  expect(await requests[0].headerValue('authorization')).toBe(`Bearer ${TOKEN}`);

  await page.getByTestId('home-view-mode-toggle').click();

  const tableRows = page.getByTestId(/^item-table-row-/);
  await expect(tableRows).toHaveCount(2);
  await expect(tableRows.first()).toContainText('Rain jacket');
  await expect(tableRows.last()).toContainText('Denim jacket');
});

test('clears the search', async ({ page }) => {
  await mockSearch(page, { itemIds: [KINDLE.id], query: { ...NO_FILTERS, names: ['Kindle'] } });
  await page.goto('/inventory');
  await searchFor(page, 'Where is my Kindle?');
  await expect(cardNames(page)).toHaveText(['Kindle Paperwhite']);
  await expect(page.getByTestId('item-search-summary')).toHaveText('1 result');

  await page.getByTestId('item-search-clear').click();

  await expect(cardNames(page)).toHaveCount(4);
  await expect(page.getByTestId('item-count-display')).toHaveText('4 items');
  await expect(page.getByTestId('item-search-summary')).toBeHidden();
  await expect(page.getByTestId('item-search-input')).toHaveValue('');
});

test('brings the results back after an item', async ({ page }) => {
  const requests = await mockSearch(page, {
    itemIds: [RAIN_JACKET.id, WOOL_SCARF.id],
    query: { ...NO_FILTERS, similarTo: 'denim jacket' },
  });
  await page.route(`**/api/items/${RAIN_JACKET.id}`, (route) =>
    route.fulfill({ json: RAIN_JACKET }),
  );
  const noPhoto: ErrorResponse = { error: { code: 'not_found', message: 'No photo' }, usage: null };
  await page.route(`**/api/items/${RAIN_JACKET.id}/photo`, (route) =>
    route.fulfill({ status: 404, json: noPhoto }),
  );
  await page.goto('/inventory');
  await searchFor(page, 'something like my denim jacket');
  await expect(cardNames(page)).toHaveText(['Rain jacket', 'Wool scarf']);

  await page.getByTestId(`item-card-${RAIN_JACKET.id}`).click();
  await expect(page.getByTestId('item-detail-name')).toHaveText('Rain jacket');
  await page.getByTestId('item-detail-back-home-link').click();

  await expect(cardNames(page)).toHaveText(['Rain jacket', 'Wool scarf']);
  await expect(page.getByTestId('item-search-summary')).toHaveText('2 results · like denim jacket');
  await expect(page.getByTestId('item-search-input')).toHaveValue('something like my denim jacket');

  await page.getByTestId(`item-card-${RAIN_JACKET.id}`).click();
  await expect(page.getByTestId('item-detail-name')).toHaveText('Rain jacket');
  await page.goBack();

  await expect(cardNames(page)).toHaveText(['Rain jacket', 'Wool scarf']);
  await expect(page).toHaveURL(/\/inventory$/);
  // The cached results came back, without another billed search.
  expect(requests).toHaveLength(1);
});

test('says when nothing matches', async ({ page }) => {
  await mockSearch(page, { itemIds: [], query: { ...NO_FILTERS, container: 'toolbox' } });
  await page.goto('/inventory');

  await searchFor(page, "What's in my toolbox?");

  await expect(page.getByTestId('item-search-no-results')).toBeVisible();
  await expect(page.getByTestId('item-search-summary')).toHaveText('0 results · in toolbox');
  await expect(cardNames(page)).toHaveCount(0);
});

test('retries a failed search', async ({ page }) => {
  let isFailing = true;
  await page.route('**/api/search', (route) => {
    if (isFailing) {
      // What the dev proxy sends while the backend is down
      return route.fulfill({ status: 500, contentType: 'text/plain', body: '' });
    }
    const response: SearchResponse = { itemIds: [KINDLE.id], query: null };
    return route.fulfill({ json: response });
  });
  await page.goto('/inventory');

  await searchFor(page, 'kindle');

  // The query client retries three times first, for about seven seconds.
  await expect(page.getByTestId('item-search-error')).toContainText("Couldn't search the items.", {
    timeout: 15_000,
  });
  isFailing = false;
  await page.getByTestId('item-search-error-retry-button').click();

  await expect(cardNames(page)).toHaveText(['Kindle Paperwhite']);
  await expect(page.getByTestId('item-search-error')).toBeHidden();
});
