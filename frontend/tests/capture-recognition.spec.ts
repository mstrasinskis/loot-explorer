import path from 'node:path';
import { expect, type Page, type Request, type Route, test } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import { mockEmptyConversation } from './utils/assistant-utils';
import { makeSignInSecret, storeSignIn } from './utils/account-utils';
import { makeApiItem } from './utils/item-utils';
import { uploadPhoto } from './utils/photo-utils';
import { mockVersion } from './utils/version-utils';

type AccountResponse = components['schemas']['AccountResponse'];
type DetectedItem = components['schemas']['DetectedItem'];
type DuplicatesRequest = components['schemas']['DuplicatesRequest'];
type DuplicatesResponse = components['schemas']['DuplicatesResponse'];
type ErrorCode = components['schemas']['ErrorDetail']['code'];
type ErrorResponse = components['schemas']['ErrorResponse'];
type ItemListResponse = components['schemas']['ItemListResponse'];
type PasskeyList = components['schemas']['PasskeyList'];
type Profile = components['schemas']['Profile'];
type RecognizeResponse = components['schemas']['RecognizeResponse'];
type UsageResponse = components['schemas']['UsageResponse'];

const DEMO_PHOTO = path.join(import.meta.dirname, 'assets', 'demo-small-stuff-01.jpg');
const SECRET = makeSignInSecret();
const UNAVAILABLE_MESSAGE = 'Photo analysis is unavailable right now. Try again later.';
const USAGE = {
  model: 'google/gemini-3.5-flash-lite',
  promptTokens: 1850,
  completionTokens: 420,
  totalTokens: 2270,
  costCents: 0.0321,
};
const PRIVACY_USAGE = {
  model: 'google/gemini-3.5-flash-lite',
  promptTokens: 1300,
  completionTokens: 40,
  totalTokens: 1340,
  costCents: 0.009,
};

const detectedItem = (name: string, box: DetectedItem['box_2d']): DetectedItem => ({
  box_2d: box,
  name,
  notes: [`A ${name.toLowerCase()} on a desk.`, 'Used for office work.'],
  functions: ['serves office work'],
  category: 'home',
  colors: ['black'],
  purchasePrice: 20,
});

const errorResponse = (
  code: ErrorCode,
  usage: ErrorResponse['usage'] = null,
  categories: ErrorResponse['error']['categories'] = null,
): ErrorResponse => ({
  error: { code, message: 'Developer text that the UI never shows.', categories },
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

// The usage test reads its dates as the en-US locale writes them.
test.use({ locale: 'en-US' });

test.beforeEach(async ({ page }) => {
  await storeSignIn(page, SECRET);
  // The capture screen reads the catalog for names already taken and for the similar items.
  const catalog: ItemListResponse = { items: [] };
  await page.route('**/api/items', (route) => route.fulfill({ json: catalog }));
  // The glob above does not match this path. No stored item looks like a recognized one.
  await mockDuplicateCheck(page, () => []);
  // Saving or cancelling the review returns to the home page.
  await mockEmptyConversation(page);
});

const analyzeDemoPhoto = async (page: Page): Promise<void> => {
  await page.goto('/capture');
  await uploadPhoto(page, page.getByRole('button', { name: 'Open camera' }), DEMO_PHOTO);
};

test('shows the recognized items as rows', async ({ page }) => {
  const response: RecognizeResponse = {
    items: [
      detectedItem('Desk lamp', [100, 100, 500, 400]),
      detectedItem('Stapler', [550, 500, 900, 900]),
    ],
    usage: USAGE,
    privacyUsage: PRIVACY_USAGE,
  };
  await page.route('**/api/recognize', (route) => route.fulfill({ json: response }));
  const sentRequest = page.waitForRequest('**/api/recognize');

  await analyzeDemoPhoto(page);

  await expect(page.getByRole('heading', { name: 'Desk lamp' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Stapler' })).toBeVisible();
  await expect(page.getByTestId('capture-total-cost')).toHaveText(
    'Privacy check 0.009 ¢ · Recognized for 0.0321 ¢',
  );

  const request = await sentRequest;
  expect(request.method()).toBe('POST');
  expect(await request.headerValue('x-requested-with')).toBe('loot-explorer');
  expect(await request.headerValue('authorization')).toBe(`Bearer ${SECRET}`);
  const multipart = request.postDataBuffer()?.toString('latin1') ?? '';
  expect(multipart).toContain('name="image"');
  expect(multipart).toContain('Content-Type: image/jpeg');
});

// `retry`: whether *Try again* is offered, which an answer about the photo itself never gets, so
// that a turned-away photo is retaken rather than sent until a check lets it through.
const FAILURES: {
  title: string;
  response: Parameters<Route['fulfill']>[0];
  message: string;
  retry: boolean;
}[] = [
  {
    title: 'personal_data, which the privacy check found',
    response: {
      status: 422,
      json: errorResponse('personal_data', PRIVACY_USAGE, ['document', 'vehicle_plate']),
    },
    message:
      'This photo shows personal data: a document, card or screen and a vehicle plate. Retake ' +
      'it with nothing personal in view, the background and reflections included.',
    retry: false,
  },
  {
    title: 'low_confidence',
    response: { status: 422, json: errorResponse('low_confidence') },
    message: 'This photo is too unclear to analyze safely. Retake it with the items fully visible.',
    retry: true,
  },
  {
    title: 'not_configured',
    response: { status: 503, json: errorResponse('not_configured') },
    message: UNAVAILABLE_MESSAGE,
    retry: true,
  },
  {
    title: 'a billed invalid_model_output',
    response: { status: 502, json: errorResponse('invalid_model_output', USAGE) },
    message: 'Photo analysis returned an invalid result. Try again with a clearer photo.',
    retry: true,
  },
  {
    title: 'the empty 500 that the dev proxy sends while the backend is down',
    response: { status: 500, contentType: 'text/plain', body: '' },
    message: UNAVAILABLE_MESSAGE,
    retry: true,
  },
];

for (const failure of FAILURES) {
  test(`shows the mapped message for ${failure.title}`, async ({ page }) => {
    await page.route('**/api/recognize', (route) => route.fulfill(failure.response));

    await analyzeDemoPhoto(page);

    await expect(page.getByTestId('capture-analysis-error')).toContainText(failure.message);
    await expect(page.getByTestId('capture-retry-analysis-button')).toHaveCount(
      failure.retry ? 1 : 0,
    );
  });
}

test('says when the server cannot be reached', async ({ page }) => {
  await page.route('**/api/recognize', (route) => route.abort('internetdisconnected'));

  await analyzeDemoPhoto(page);

  await expect(page.getByTestId('capture-analysis-error')).toContainText(
    "Can't reach the Loot Explorer server. Check your connection and try again.",
  );
});

test('shows the usage that the server recorded, with dictation and privacy checks apart', async ({
  page,
}) => {
  const account: AccountResponse = {
    createdAt: Date.now(),
    itemCount: 0,
    name: 'Sam',
    signedInBy: 'password',
    chatMode: 'quick',
  };
  const usage: UsageResponse = {
    requestCount: 4,
    totalTokens: 9080,
    totalCents: 0.1284,
    firstRequestAt: new Date(2026, 8, 1, 12).getTime(),
    lastRequestAt: new Date(2026, 8, 24, 12).getTime(),
    transcription: { requestCount: 1, totalTokens: 82, totalCents: 0.0148 },
    privacy: { requestCount: 2, totalTokens: 2680, totalCents: 0.018 },
  };
  const profile: Profile = { notes: [] };
  const passkeys: PasskeyList = { passkeys: [] };
  await page.route('**/api/accounts/me', (route) => route.fulfill({ json: account }));
  await page.route('**/api/usage', (route) => route.fulfill({ json: usage }));
  await page.route('**/api/profile', (route) => route.fulfill({ json: profile }));
  await page.route('**/api/passkeys', (route) => route.fulfill({ json: passkeys }));
  await mockVersion(page);
  const sentRequest = page.waitForRequest('**/api/usage');

  await page.goto('/settings');

  await expect(page.getByTestId('settings-ai-date-range')).toHaveText(
    'Sep 1 – 24, 2026 · 4 requests',
  );
  await expect(page.getByTestId('settings-ai-total-tokens')).toHaveText('9.08K');
  await expect(page.getByTestId('settings-ai-total-cost')).toHaveText('0.1284 ¢');
  await expect(page.getByTestId('settings-ai-average-tokens')).toHaveText('2.27K');
  await expect(page.getByTestId('settings-ai-average-cost')).toHaveText('0.0321 ¢');
  await expect(page.getByTestId('settings-ai-dictation-summary')).toHaveText(
    'Dictation · 1 request',
  );
  await expect(page.getByTestId('settings-ai-dictation-tokens')).toHaveText('82');
  await expect(page.getByTestId('settings-ai-dictation-cost')).toHaveText('0.0148 ¢');
  await expect(page.getByTestId('settings-ai-privacy-summary')).toHaveText(
    'Privacy checks · 2 requests',
  );
  await expect(page.getByTestId('settings-ai-privacy-tokens')).toHaveText('2.68K');
  await expect(page.getByTestId('settings-ai-privacy-cost')).toHaveText('0.018 ¢');
  expect(await (await sentRequest).headerValue('authorization')).toBe(`Bearer ${SECRET}`);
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
    privacyUsage: PRIVACY_USAGE,
  };
  await page.route('**/api/recognize', (route) => route.fulfill({ json: response }));

  await analyzeDemoPhoto(page);

  await expect(page.getByTestId('capture-item-similar-list-1')).toBeVisible();
  await expect(page.getByTestId('capture-item-similar-row-1-1')).toBeVisible();
  await expect(page.getByTestId('capture-item-similar-name-1-1')).toHaveText('Old desk lamp');
  await expect(page.getByTestId('capture-item-similar-list-2')).toBeHidden();
  // Both stay kept until the person answers, and the answer sets the item's switch.
  await expect(page.getByRole('button', { name: 'Keep 2 things' })).toBeEnabled();
  await page.getByTestId('capture-item-skip-1').click();
  await expect(page.getByTestId('capture-item-skip-1')).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByTestId('capture-item-ignore-toggle-1')).not.toBeChecked();
  await expect(page.getByRole('button', { name: 'Keep 1 thing' })).toBeEnabled();
  expect(checks).toHaveLength(1);
  expect(checks[0].items).toEqual(
    ['Desk lamp', 'Stapler'].map((name) => ({
      key: expect.any(String),
      name,
      category: 'home',
      colors: ['black'],
      notes: [`A ${name.toLowerCase()} on a desk.`, 'Used for office work.'],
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
    privacyUsage: PRIVACY_USAGE,
  };
  await page.route('**/api/recognize', (route) => route.fulfill({ json: response }));

  await analyzeDemoPhoto(page);

  // The query client retries three times first, for about seven seconds.
  await expect(page.getByTestId('capture-similar-check-error')).toContainText(
    "Couldn't check whether you already have these items. You can still add them.",
    { timeout: 15_000 },
  );
  await expect(page.getByRole('button', { name: 'Keep 1 thing' })).toBeEnabled();
  isFailing = false;
  await page.getByTestId('capture-similar-check-retry').click();

  await expect(page.getByTestId('capture-similar-check-error')).toBeHidden();
  await expect(page.getByTestId('capture-item-similar-list-1')).toBeHidden();
});

type ItemWrite = { method: string; path: string; json: unknown; multipart: string };

/** Answer each write to an item with the stored item, or fail it, and keep the writes in order. */
const mockItemWrites = async (page: Page, isFailing = false): Promise<ItemWrite[]> => {
  const writes: ItemWrite[] = [];
  // A regex, because the glob `**/api/items/*` would catch the duplicate check too.
  await page.route(/\/api\/items\/[0-9a-f-]{36}(\/photo)?$/, (route) => {
    const request = route.request();
    const isPhoto = request.url().endsWith('/photo');
    writes.push({
      method: request.method(),
      path: new URL(request.url()).pathname,
      json: isPhoto ? null : request.postDataJSON(),
      multipart: isPhoto ? (request.postDataBuffer()?.toString('latin1') ?? '') : '',
    });
    return isFailing
      ? route.fulfill({ status: 500, contentType: 'text/plain', body: '' })
      : route.fulfill({ json: makeApiItem('Stored item') });
  });
  return writes;
};

/** Answer every recognition with `response`, and keep the requests that asked for one. */
const mockRecognition = async (
  page: Page,
  response: Parameters<Route['fulfill']>[0],
): Promise<Request[]> => {
  const requests: Request[] = [];
  await page.route('**/api/recognize', (route) => {
    requests.push(route.request());
    return route.fulfill(response);
  });
  return requests;
};

// The chat's *Add from a photo* opens the review as a history entry after the chat's, as a person
// reaches it.
const analyzeDemoPhotoFromChat = async (page: Page): Promise<void> => {
  await page.goto('/');
  await uploadPhoto(page, page.getByTestId('home-add-item-button'), DEMO_PHOTO);
  await expect(page).toHaveURL('/capture');
};

/** Open the review of a lamp and a stapler, and return the recognitions that the app asked for. */
const reviewLampAndStapler = async (
  page: Page,
  analyze: (page: Page) => Promise<void> = analyzeDemoPhoto,
): Promise<Request[]> => {
  const response: RecognizeResponse = {
    items: [
      detectedItem('Desk lamp', [100, 100, 500, 400]),
      detectedItem('Stapler', [550, 500, 900, 900]),
    ],
    usage: USAGE,
    privacyUsage: PRIVACY_USAGE,
  };
  const recognitions = await mockRecognition(page, { json: response });
  await analyze(page);
  await expect(page.getByRole('heading', { name: 'Stapler' })).toBeVisible();
  return recognitions;
};

test('adds the kept items as edited, each with its photo, and returns to the chat', async ({
  page,
}) => {
  const writes = await mockItemWrites(page);
  await reviewLampAndStapler(page);

  await page.getByTestId('capture-item-edit-button-1').click();
  await page.getByTestId('item-edit-name-input').fill('Reading lamp');
  await page.getByTestId('item-edit-note-input-1').fill('A lamp on the desk.');
  await page.getByTestId('item-edit-note-remove-button-2').click();
  await page.getByTestId('item-edit-save-button').click();
  await expect(page.getByTestId('item-edit-dialog')).toBeHidden();
  await expect(page.getByRole('heading', { name: 'Reading lamp' })).toBeVisible();
  await expect(page.getByTestId('capture-item-notes-1')).toHaveText('A lamp on the desk.');
  await page.getByTestId('capture-item-ignore-toggle-2').click();
  await page.getByRole('button', { name: 'Keep 1 thing' }).click();

  await expect(page).toHaveURL('/');
  await expect(page.getByTestId('assistant-input')).toBeVisible();
  // A new item is written before its photo.
  const itemPath = writes[0]?.path;
  expect(writes.map(({ method, path }) => `${method} ${path}`)).toEqual([
    `PUT ${itemPath}`,
    `PUT ${itemPath}/photo`,
  ]);
  // The edited note is the user's, and the removed one is gone.
  expect(writes[0].json).toMatchObject({
    name: 'Reading lamp',
    notes: [{ text: 'A lamp on the desk.', source: 'user', relatedItemId: null }],
    category: 'home',
    purchasePrice: 20,
  });
  expect(writes[1].multipart).toContain('name="image"');
});

test('cancels a review that the person left as it was, without a question or a save', async ({
  page,
}) => {
  const writes = await mockItemWrites(page);
  await reviewLampAndStapler(page);

  await page.getByRole('button', { name: 'Cancel' }).click();

  await expect(page).toHaveURL('/');
  await expect(page.getByTestId('assistant-input')).toBeVisible();
  expect(writes).toEqual([]);
});

test('keeps the review when saving fails', async ({ page }) => {
  await mockItemWrites(page, true);
  await reviewLampAndStapler(page);

  await page.getByRole('button', { name: 'Keep 2 things' }).click();

  await expect(page.getByTestId('app-dialog-title')).toHaveText('Save failed');
  await page.getByTestId('app-dialog-confirm-button').click();
  await expect(page).toHaveURL('/capture');
  await expect(page.getByRole('heading', { name: 'Desk lamp' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Keep 2 things' })).toBeEnabled();
});

test('asks before cancelling a review that the person changed, and leaves none behind', async ({
  page,
}) => {
  const writes = await mockItemWrites(page);
  await reviewLampAndStapler(page, analyzeDemoPhotoFromChat);
  await page.getByTestId('capture-item-ignore-toggle-2').click();

  await page.getByRole('button', { name: 'Cancel' }).click();
  await expect(page.getByTestId('app-dialog-title')).toHaveText('Discard this review?');
  await page.getByTestId('app-dialog-cancel-button').click();

  await expect(page).toHaveURL('/capture');
  await expect(page.getByRole('button', { name: 'Keep 1 thing' })).toBeEnabled();

  await page.getByRole('button', { name: 'Cancel' }).click();
  await page.getByTestId('app-dialog-confirm-button').click();

  await expect(page).toHaveURL('/');
  await expect(page.getByTestId('assistant-input')).toBeVisible();
  // The chat took the review's history entry, so the entry before it is the chat's too.
  await page.goBack();
  await expect(page).toHaveURL('/');
  await expect(page.getByTestId('assistant-input')).toBeVisible();
  expect(writes).toEqual([]);
});

test('leaves no review to go back to after a save', async ({ page }) => {
  const writes = await mockItemWrites(page);
  const recognitions = await reviewLampAndStapler(page, analyzeDemoPhotoFromChat);

  await page.getByRole('button', { name: 'Keep 2 things' }).click();
  await expect(page.getByText('Added 2 things to your catalog.')).toBeVisible();
  await page.goBack();

  await expect(page).toHaveURL('/');
  await expect(page.getByTestId('assistant-input')).toBeVisible();
  expect(recognitions).toHaveLength(1);
  // Each of the two items with its photo, once.
  expect(writes).toHaveLength(4);
});

// A recognition is a billed call. Its answer stays in the review's history entry, so an entry that
// is opened again shows that answer, and its photo goes to no model a second time.
test('shows the review again after a reload, without another recognition', async ({ page }) => {
  const recognitions = await reviewLampAndStapler(page);

  await page.reload();

  await expect(page.getByRole('heading', { name: 'Desk lamp' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Stapler' })).toBeVisible();
  await expect(page.getByTestId('capture-total-cost')).toHaveText(
    'Privacy check 0.009 ¢ · Recognized for 0.0321 ¢',
  );
  await expect(page.getByRole('button', { name: 'Keep 2 things' })).toBeEnabled();
  expect(recognitions).toHaveLength(1);
});

test('shows the review again when the person comes back to it, without another recognition', async ({
  page,
}) => {
  const recognitions = await reviewLampAndStapler(page, analyzeDemoPhotoFromChat);

  await page.goBack();
  await expect(page).toHaveURL('/');
  await expect(page.getByTestId('assistant-input')).toBeVisible();
  await page.goForward();

  await expect(page).toHaveURL('/capture');
  await expect(page.getByRole('heading', { name: 'Desk lamp' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Stapler' })).toBeVisible();
  expect(recognitions).toHaveLength(1);
});

test('does not send a turned-away photo again after a reload', async ({ page }) => {
  const recognitions = await mockRecognition(page, {
    status: 422,
    json: errorResponse('personal_data', PRIVACY_USAGE, ['document', 'vehicle_plate']),
  });
  const refusal =
    'This photo shows personal data: a document, card or screen and a vehicle plate. Retake ' +
    'it with nothing personal in view, the background and reflections included.';
  await analyzeDemoPhoto(page);
  await expect(page.getByTestId('capture-analysis-error')).toContainText(refusal);

  await page.reload();

  await expect(page.getByTestId('capture-analysis-error')).toContainText(refusal);
  await expect(page.getByTestId('capture-retry-analysis-button')).toHaveCount(0);
  expect(recognitions).toHaveLength(1);
});

// A failure that is not about the photo is not kept, so the photo gets another try.
test('sends the photo again after a reload when its recognition failed', async ({ page }) => {
  const recognitions = await mockRecognition(page, {
    status: 502,
    json: errorResponse('provider_error'),
  });
  await analyzeDemoPhoto(page);
  await expect(page.getByTestId('capture-retry-analysis-button')).toBeVisible();

  await page.reload();

  await expect(page.getByTestId('capture-retry-analysis-button')).toBeVisible();
  expect(recognitions).toHaveLength(2);
});
