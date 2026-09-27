import path from 'node:path';
import { expect, type Page, type Route, test } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import { makeToken, storeAccountToken } from './utils/account-utils';
import { makeApiItem } from './utils/item-utils';
import { uploadPhoto } from './utils/photo-utils';

type AccountResponse = components['schemas']['AccountResponse'];
type DetectedItem = components['schemas']['DetectedItem'];
type DuplicatesRequest = components['schemas']['DuplicatesRequest'];
type DuplicatesResponse = components['schemas']['DuplicatesResponse'];
type ErrorCode = components['schemas']['ErrorDetail']['code'];
type ErrorResponse = components['schemas']['ErrorResponse'];
type ItemListResponse = components['schemas']['ItemListResponse'];
type RecognizeResponse = components['schemas']['RecognizeResponse'];
type UsageResponse = components['schemas']['UsageResponse'];

const DEMO_PHOTO = path.join(import.meta.dirname, 'assets', 'demo-small-stuff-01.jpg');
const TOKEN = makeToken();
const UNAVAILABLE_MESSAGE = 'Photo analysis is unavailable right now. Try again later.';
const USAGE = {
  model: 'google/gemini-3.5-flash-lite',
  promptTokens: 1850,
  completionTokens: 420,
  totalTokens: 2270,
  costCents: 0.0321,
};

const detectedItem = (name: string, box: DetectedItem['box_2d']): DetectedItem => ({
  box_2d: box,
  name,
  description: `A ${name.toLowerCase()} on a desk.`,
  longDescription: `A ${name.toLowerCase()} on a desk, photographed from above.`,
  category: 'home',
  size: 'S',
  tags: ['desk'],
  color: 'black',
  material: 'plastic',
  weight: 0.5,
  purchasePrice: 20,
  volumeEstimate: {
    dimensionsCm: { width: 20, height: 10, depth: 5 },
    compressibility: 'none',
    confidence: 0.6,
  },
  orientation: 'horizontal',
});

const errorResponse = (code: ErrorCode, usage: ErrorResponse['usage'] = null): ErrorResponse => ({
  error: { code, message: 'Developer text that the UI never shows.' },
  usage,
});

/** Answer each duplicate check with the candidates that `findCandidates` gives each item. */
const mockDuplicateCheck = async (
  page: Page,
  findCandidates: (item: DuplicatesRequest['items'][number]) => string[],
): Promise<DuplicatesRequest[]> => {
  const requests: DuplicatesRequest[] = [];
  await page.route('**/api/items/duplicates', (route) => {
    const request = route.request().postDataJSON() as DuplicatesRequest;
    requests.push(request);
    const response: DuplicatesResponse = {
      results: request.items.map((item) => ({ key: item.key, candidates: findCandidates(item) })),
    };
    return route.fulfill({ json: response });
  });
  return requests;
};

test.beforeEach(async ({ page }) => {
  await storeAccountToken(page, TOKEN);
  // The capture screen reads the catalog for names already taken and for the similar items.
  const catalog: ItemListResponse = { items: [] };
  await page.route('**/api/items', (route) => route.fulfill({ json: catalog }));
  // The glob above does not match this path. No stored item looks like a recognized one.
  await mockDuplicateCheck(page, () => []);
});

const analyzeDemoPhoto = async (page: Page): Promise<void> => {
  await page.goto('/inventory/capture');
  await uploadPhoto(page, page.getByRole('button', { name: 'Open Camera' }), DEMO_PHOTO);
};

test('shows the recognized items as cards', async ({ page }) => {
  const response: RecognizeResponse = {
    items: [
      detectedItem('Desk lamp', [100, 100, 500, 400]),
      detectedItem('Stapler', [550, 500, 900, 900]),
    ],
    usage: USAGE,
  };
  await page.route('**/api/recognize', (route) => route.fulfill({ json: response }));
  const sentRequest = page.waitForRequest('**/api/recognize');

  await analyzeDemoPhoto(page);

  await expect(page.getByRole('heading', { name: 'Desk lamp' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Stapler' })).toBeVisible();
  await expect(page.getByTestId('capture-total-cost')).toContainText('0.0321');

  const request = await sentRequest;
  expect(request.method()).toBe('POST');
  expect(await request.headerValue('x-requested-with')).toBe('saccus');
  expect(await request.headerValue('authorization')).toBe(`Bearer ${TOKEN}`);
  const multipart = request.postDataBuffer()?.toString('latin1') ?? '';
  expect(multipart).toContain('name="image"');
  expect(multipart).toContain('Content-Type: image/jpeg');
});

const FAILURES: { title: string; response: Parameters<Route['fulfill']>[0]; message: string }[] = [
  {
    title: 'low_confidence',
    response: { status: 422, json: errorResponse('low_confidence') },
    message: 'This photo is too unclear to analyze safely. Retake it with the items fully visible.',
  },
  {
    title: 'not_configured',
    response: { status: 503, json: errorResponse('not_configured') },
    message: UNAVAILABLE_MESSAGE,
  },
  {
    title: 'a billed invalid_model_output',
    response: { status: 502, json: errorResponse('invalid_model_output', USAGE) },
    message: 'Photo analysis returned an invalid result. Try again with a clearer photo.',
  },
  {
    title: 'the empty 500 that the dev proxy sends while the backend is down',
    response: { status: 500, contentType: 'text/plain', body: '' },
    message: UNAVAILABLE_MESSAGE,
  },
];

for (const failure of FAILURES) {
  test(`shows the mapped message for ${failure.title}`, async ({ page }) => {
    await page.route('**/api/recognize', (route) => route.fulfill(failure.response));

    await analyzeDemoPhoto(page);

    await expect(page.getByTestId('capture-analysis-error')).toContainText(failure.message);
  });
}

test('says when the server cannot be reached', async ({ page }) => {
  await page.route('**/api/recognize', (route) => route.abort('internetdisconnected'));

  await analyzeDemoPhoto(page);

  await expect(page.getByTestId('capture-analysis-error')).toContainText(
    "Can't reach the Saccus server. Check your connection and try again.",
  );
});

test('shows the usage that the server recorded', async ({ page }) => {
  const account: AccountResponse = { createdAt: Date.now(), itemCount: 0 };
  const usage: UsageResponse = {
    requestCount: 2,
    totalTokens: 4540,
    totalCents: 0.0642,
    firstRequestAt: new Date(2026, 8, 1, 12).getTime(),
    lastRequestAt: new Date(2026, 8, 24, 12).getTime(),
  };
  await page.route('**/api/accounts/me', (route) => route.fulfill({ json: account }));
  await page.route('**/api/usage', (route) => route.fulfill({ json: usage }));
  const sentRequest = page.waitForRequest('**/api/usage');

  await page.goto('/settings');

  await expect(page.getByTestId('settings-ai-date-range')).toHaveText('2026-09-01 - 2026-09-24');
  await expect(page.getByTestId('settings-ai-total-tokens')).toHaveText('4,540 tokens');
  await expect(page.getByTestId('settings-ai-total-cost')).toHaveText('0.0642 ¢');
  await expect(page.getByTestId('settings-ai-average-tokens')).toHaveText('2,270 tokens');
  await expect(page.getByTestId('settings-ai-average-cost')).toHaveText('0.0321 ¢');
  expect(await (await sentRequest).headerValue('authorization')).toBe(`Bearer ${TOKEN}`);
});

test('warns about items that the catalog may already hold', async ({ page }) => {
  const storedLamp = makeApiItem('Old desk lamp', { category: 'home' });
  const catalog: ItemListResponse = { items: [storedLamp] };
  await page.route('**/api/items', (route) => route.fulfill({ json: catalog }));
  const checks = await mockDuplicateCheck(page, (item) =>
    item.name === 'Desk lamp' ? [storedLamp.id] : [],
  );
  const response: RecognizeResponse = {
    items: [
      detectedItem('Desk lamp', [100, 100, 500, 400]),
      detectedItem('Stapler', [550, 500, 900, 900]),
    ],
    usage: USAGE,
  };
  await page.route('**/api/recognize', (route) => route.fulfill({ json: response }));

  await analyzeDemoPhoto(page);

  await expect(page.getByTestId('capture-item-similar-list-1')).toBeVisible();
  await page.getByTestId('capture-item-similar-row-1-1').hover();
  await expect(page.getByRole('tooltip')).toHaveText('Old desk lamp');
  await expect(page.getByTestId('capture-item-similar-list-2')).toBeHidden();
  expect(checks).toHaveLength(1);
  expect(checks[0].items).toEqual(
    ['Desk lamp', 'Stapler'].map((name) => ({
      key: expect.any(String),
      name,
      description: `A ${name.toLowerCase()} on a desk.`,
      longDescription: `A ${name.toLowerCase()} on a desk, photographed from above.`,
      category: 'home',
      tags: ['desk'],
      color: 'black',
      material: 'plastic',
    })),
  );
});

test('offers a retry when the duplicate check fails, and still adds the items', async ({
  page,
}) => {
  let isFailing = true;
  await page.route('**/api/items/duplicates', (route) =>
    isFailing
      ? route.fulfill({ status: 502, json: errorResponse('provider_error') })
      : route.fallback(),
  );
  const response: RecognizeResponse = {
    items: [detectedItem('Desk lamp', [100, 100, 500, 400])],
    usage: USAGE,
  };
  await page.route('**/api/recognize', (route) => route.fulfill({ json: response }));

  await analyzeDemoPhoto(page);

  // The query client retries three times first, for about seven seconds.
  await expect(page.getByTestId('capture-similar-check-error')).toContainText(
    "Couldn't check whether you already have these items. You can still add them.",
    { timeout: 15_000 },
  );
  await expect(page.getByRole('button', { name: 'Add 1 Items' })).toBeEnabled();
  isFailing = false;
  await page.getByTestId('capture-similar-check-retry').click();

  await expect(page.getByTestId('capture-similar-check-error')).toBeHidden();
  await expect(page.getByTestId('capture-item-similar-list-1')).toBeHidden();
});
