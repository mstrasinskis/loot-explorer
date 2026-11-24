import path from 'node:path';
import { expect, type Page, type Request, type Route, test } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import { mockEmptyConversation } from './utils/assistant-utils';
import { makeSignInSecret, storeSignIn } from './utils/account-utils';
import { makeApiItem } from './utils/item-utils';
import { uploadPhoto } from './utils/photo-utils';

type ApiItem = components['schemas']['Item'];
type ErrorResponse = components['schemas']['ErrorResponse'];
type ItemInput = components['schemas']['ItemInput'];
type ItemListResponse = components['schemas']['ItemListResponse'];
type PhotoCheckResponse = components['schemas']['PhotoCheckResponse'];

const DEMO_PHOTO = path.join(import.meta.dirname, 'assets', 'demo-small-stuff-01.jpg');
const SECRET = makeSignInSecret();

const PHOTO_ACCEPTED: PhotoCheckResponse = {
  usage: {
    model: 'google/gemini-3.5-flash-lite',
    promptTokens: 1300,
    completionTokens: 40,
    totalTokens: 1340,
    costCents: 0.009,
  },
};

const errorResponse = (code: 'not_found' | 'provider_error'): ErrorResponse => ({
  error: { code, message: 'Developer text that the UI never shows.' },
  usage: null,
});

/** The bytes of the photo in a check's multipart body, whose boundary differs per request. */
const sentPhoto = (request: Request | undefined): string => {
  const body = request?.postDataBuffer()?.toString('latin1') ?? '';
  return body.slice(body.indexOf('\r\n\r\n') + 4, body.lastIndexOf('\r\n--'));
};

/** Answer the privacy checks of the photos in turn with `answers`, and keep their requests. */
const mockPhotoCheck = async (
  page: Page,
  answers: Parameters<Route['fulfill']>[0][],
): Promise<Request[]> => {
  const requests: Request[] = [];
  await page.route('**/api/photos/check', (route) => {
    const answer = answers[requests.length];
    requests.push(route.request());
    if (answer === undefined) throw new Error('The test mocked fewer checks than the app sent');
    return route.fulfill(answer);
  });
  return requests;
};

type ItemRequest = { method: string; path: string; json: unknown };

/**
 * Serve `item` as the server stores it, without a photo: reads get its current fields, a PUT
 * replaces them, a photo's PUT gives it a new photo version, and a DELETE removes it. A read of the
 * photo gets 404, because the app keeps the photo it uploaded. Keep the writes in their order.
 */
const mockStoredItem = async (page: Page, item: ApiItem): Promise<ItemRequest[]> => {
  let stored: ApiItem | null = item;
  const writes: ItemRequest[] = [];
  await page.route(`**/api/items/${item.id}`, (route) => {
    const request = route.request();
    const method = request.method();
    if (method !== 'GET') {
      writes.push({ method, path: new URL(request.url()).pathname, json: request.postDataJSON() });
    }
    if (method === 'PUT' && stored !== null) {
      stored = { ...stored, ...(request.postDataJSON() as ItemInput) };
    } else if (method === 'DELETE') {
      stored = null;
      return route.fulfill({ status: 204 });
    }
    return stored === null
      ? route.fulfill({ status: 404, json: errorResponse('not_found') })
      : route.fulfill({ json: stored });
  });
  await page.route(`**/api/items/${item.id}/photo`, (route) => {
    const request = route.request();
    if (request.method() === 'GET') {
      return route.fulfill({ status: 404, json: errorResponse('not_found') });
    }
    writes.push({ method: request.method(), path: new URL(request.url()).pathname, json: null });
    if (stored !== null) stored = { ...stored, photoVersion: `version${writes.length}` };
    return route.fulfill({ json: stored ?? item });
  });
  return writes;
};

/** The fields of `item` that a PUT sends. */
const toItemInput = ({ id, creationTime, lastEditedTime, photoVersion, ...input }: ApiItem) =>
  input;

test.beforeEach(async ({ page }) => {
  await storeSignIn(page, SECRET);
  // The chat under the dialog reads the catalog for the thumbnails of the cited items.
  const catalog: ItemListResponse = { items: [] };
  await page.route('**/api/items', (route) => route.fulfill({ json: catalog }));
  await mockEmptyConversation(page);
});

test('opens an item by its URL without arrows, and closes to the chat', async ({ page }) => {
  const lamp = makeApiItem('Desk lamp', { category: 'home' });
  await mockStoredItem(page, lamp);

  await page.goto(`/item/${lamp.id}`);

  const dialog = page.getByTestId('item-dialog');
  await expect(dialog.getByTestId('item-detail-name')).toHaveText('Desk lamp');
  await expect(dialog.getByTestId('item-dialog-position')).toHaveCount(0);
  await expect(dialog.getByTestId('item-dialog-previous')).toHaveCount(0);
  await expect(dialog.getByTestId('item-dialog-next')).toHaveCount(0);

  await dialog.getByTestId('item-dialog-close').click();

  await expect(dialog).toHaveCount(0);
  await expect(page).toHaveURL('/');
  await expect(page.getByTestId('assistant-input')).toBeVisible();
});

test('says when the item does not exist', async ({ page }) => {
  const missingId = makeApiItem('Missing item').id;
  for (const url of [`**/api/items/${missingId}`, `**/api/items/${missingId}/photo`]) {
    await page.route(url, (route) =>
      route.fulfill({ status: 404, json: errorResponse('not_found') }),
    );
  }

  await page.goto(`/item/${missingId}`);

  await expect(page.getByTestId('item-dialog')).toContainText('Item not found');
});

test('offers a retry when the item fails to load', async ({ page }) => {
  const lamp = makeApiItem('Desk lamp');
  await mockStoredItem(page, lamp);
  let isFailing = true;
  // Registered after mockStoredItem, so Playwright tries it first.
  await page.route(`**/api/items/${lamp.id}`, (route) =>
    isFailing
      ? route.fulfill({ status: 502, json: errorResponse('provider_error') })
      : route.fallback(),
  );

  await page.goto(`/item/${lamp.id}`);

  // The query client retries three times first, for about seven seconds.
  const loadError = page.getByTestId('item-detail-load-error');
  await expect(loadError).toContainText("Couldn't load the item.", { timeout: 15_000 });
  isFailing = false;
  await page.getByTestId('item-detail-load-error-retry-button').click();

  await expect(page.getByTestId('item-detail-name')).toHaveText('Desk lamp');
  await expect(loadError).toHaveCount(0);
});

test('shows the card before its photo, and offers a retry in the place of a photo that failed', async ({
  page,
}) => {
  const lamp = makeApiItem('Desk lamp', { category: 'home', photoVersion: 'version0' });
  const writes = await mockStoredItem(page, lamp);
  let photo: 'held' | 'failing' | 'stored' = 'held';
  let releasePhoto = (): void => {};
  const held = new Promise<void>((resolve) => {
    releasePhoto = resolve;
  });
  // Registered after mockStoredItem, so Playwright tries it first, for the reads of the photo.
  await page.route(`**/api/items/${lamp.id}/photo`, async (route) => {
    if (route.request().method() !== 'GET') return route.fallback();
    if (photo === 'held') await held;
    return photo === 'stored'
      ? route.fulfill({ path: DEMO_PHOTO, contentType: 'image/jpeg' })
      : route.fulfill({ status: 404, json: errorResponse('not_found') });
  });

  await page.goto(`/item/${lamp.id}`);

  // The card, its edit and its delete stand while the photo loads.
  const dialog = page.getByTestId('item-dialog');
  await expect(dialog.getByTestId('item-detail-name')).toHaveText('Desk lamp');
  await expect(dialog.getByTestId('item-detail-photo-loading')).toBeVisible();
  await expect(dialog.getByTestId('item-detail-edit-button')).toBeEnabled();
  await expect(dialog.getByTestId('delete-item-button')).toBeEnabled();

  photo = 'failing';
  releasePhoto();

  const photoError = dialog.getByTestId('item-detail-photo-error');
  await expect(photoError).toContainText("Couldn't load the photo.");
  await expect(dialog.getByTestId('item-detail-photo-button')).toHaveCount(0);
  await expect(dialog.getByTestId('item-detail-name')).toHaveText('Desk lamp');

  // The fields saved while the photo is missing go alone, and the stored photo stays.
  await dialog.getByTestId('item-detail-edit-button').click();
  await page.getByTestId('item-edit-name-input').fill('Reading lamp');
  await page.getByTestId('item-edit-save-button').click();

  await expect(dialog.getByTestId('item-detail-name')).toHaveText('Reading lamp');
  expect(writes).toEqual([
    {
      method: 'PUT',
      path: `/api/items/${lamp.id}`,
      json: {
        ...toItemInput(lamp),
        name: 'Reading lamp',
        notes: [{ text: 'A desk lamp.', source: 'recognition', relatedItemId: null }],
      },
    },
  ]);

  photo = 'stored';
  await dialog.getByTestId('item-detail-photo-error-retry-button').click();

  await expect(dialog.getByTestId('item-detail-photo')).toBeVisible();
  await expect(photoError).toHaveCount(0);
});

test('edits the item and shows the fields that the server stored', async ({ page }) => {
  const lamp = makeApiItem('Desk lamp', { category: 'home' });
  const writes = await mockStoredItem(page, lamp);
  await page.goto(`/item/${lamp.id}`);
  const dialog = page.getByTestId('item-dialog');
  await expect(dialog.getByTestId('item-detail-name')).toHaveText('Desk lamp');

  await dialog.getByTestId('item-detail-edit-button').click();
  const saveButton = page.getByTestId('item-edit-save-button');
  await expect(saveButton).toBeDisabled();
  await page.getByTestId('item-edit-name-input').fill(' ');
  await expect(saveButton).toBeDisabled();
  await page.getByTestId('item-edit-name-input').fill('Reading lamp');
  await page.getByTestId('item-edit-note-add-button').click();
  await page.getByTestId('item-edit-note-input-2').fill('A lamp by the bed.');
  await saveButton.click();

  await expect(page.getByTestId('item-edit-dialog')).toHaveCount(0);
  await expect(dialog.getByTestId('item-detail-name')).toHaveText('Reading lamp');
  await expect(dialog.getByTestId('item-detail-note-1')).toHaveText('A desk lamp.');
  await expect(dialog.getByTestId('item-detail-note-2')).toHaveText('A lamp by the bed.');
  // The item has no photo, so the save sends none. The kept note goes without its time, as it
  // was, and the added one as the user's.
  expect(writes).toEqual([
    {
      method: 'PUT',
      path: `/api/items/${lamp.id}`,
      json: {
        ...toItemInput(lamp),
        name: 'Reading lamp',
        notes: [
          { text: 'A desk lamp.', source: 'recognition', relatedItemId: null },
          { text: 'A lamp by the bed.', source: 'user', relatedItemId: null },
        ],
      },
    },
  ]);
});

test('keeps the editor open when the save fails', async ({ page }) => {
  const lamp = makeApiItem('Desk lamp');
  await mockStoredItem(page, lamp);
  await page.route(`**/api/items/${lamp.id}`, (route) =>
    route.request().method() === 'PUT'
      ? route.fulfill({ status: 500, contentType: 'text/plain', body: '' })
      : route.fallback(),
  );
  await page.goto(`/item/${lamp.id}`);

  await page.getByTestId('item-detail-edit-button').click();
  await page.getByTestId('item-edit-name-input').fill('Reading lamp');
  await page.getByTestId('item-edit-save-button').click();

  await expect(page.getByTestId('app-dialog-title')).toHaveText('Update failed');
  await page.getByTestId('app-dialog-confirm-button').click();
  await expect(page.getByTestId('item-edit-name-input')).toHaveValue('Reading lamp');
  await expect(page.getByTestId('item-detail-name')).toHaveText('Desk lamp');
});

/** Open the editor of a stored lamp, and return the lamp's writes. */
const editStoredLamp = async (page: Page): Promise<ItemRequest[]> => {
  const lamp = makeApiItem('Desk lamp');
  const writes = await mockStoredItem(page, lamp);
  await page.goto(`/item/${lamp.id}`);
  await page.getByTestId('item-detail-edit-button').click();
  await expect(page.getByTestId('item-edit-name-input')).toHaveValue('Desk lamp');
  return writes;
};

test('asks before Escape drops the changes in the editor, and not when there are none', async ({
  page,
}) => {
  const writes = await editStoredLamp(page);
  const editor = page.getByTestId('item-edit-dialog');
  const question = page.getByTestId('app-dialog');

  await page.keyboard.press('Escape');

  // The item's card stays open under the editor.
  await expect(editor).toHaveCount(0);
  await expect(question).toHaveCount(0);
  await page.getByTestId('item-detail-edit-button').click();
  await page.getByTestId('item-edit-name-input').fill('Reading lamp');
  await page.keyboard.press('Escape');

  await expect(page.getByTestId('app-dialog-title')).toHaveText('Discard changes?');
  // Escape on the question answers no, as *Keep editing* does.
  await page.keyboard.press('Escape');
  await expect(question).toHaveCount(0);
  await expect(page.getByTestId('item-edit-name-input')).toHaveValue('Reading lamp');
  await page.keyboard.press('Escape');
  await page.getByTestId('app-dialog-cancel-button').click();
  await expect(question).toHaveCount(0);
  await expect(page.getByTestId('item-edit-name-input')).toHaveValue('Reading lamp');

  await page.keyboard.press('Escape');
  await page.getByTestId('app-dialog-confirm-button').click();

  await expect(editor).toHaveCount(0);
  await expect(question).toHaveCount(0);
  expect(writes).toEqual([]);
  // Opened again, the editor starts from the item.
  await page.getByTestId('item-detail-edit-button').click();
  await expect(page.getByTestId('item-edit-name-input')).toHaveValue('Desk lamp');
});

test('asks before the cross or a click beside the editor drops its changes', async ({ page }) => {
  await editStoredLamp(page);
  await page.getByTestId('item-edit-name-input').fill('Reading lamp');

  await page.getByTestId('item-edit-dialog').getByRole('button', { name: 'Close' }).click();

  await expect(page.getByTestId('app-dialog-title')).toHaveText('Discard changes?');
  await page.getByTestId('app-dialog-cancel-button').click();
  await expect(page.getByTestId('item-edit-name-input')).toHaveValue('Reading lamp');

  // The corner of the page is beside both the editor and the question.
  await page.mouse.click(5, 5);

  await expect(page.getByTestId('app-dialog-title')).toHaveText('Discard changes?');
  // A click beside the question answers no, and the editor stays.
  await page.mouse.click(5, 5);
  await expect(page.getByTestId('app-dialog')).toHaveCount(0);
  await expect(page.getByTestId('item-edit-name-input')).toHaveValue('Reading lamp');
});

test('drops the changes in the editor on Cancel, without a question', async ({ page }) => {
  const writes = await editStoredLamp(page);
  await page.getByTestId('item-edit-name-input').fill('Reading lamp');

  await page.getByTestId('item-edit-cancel-button').click();

  await expect(page.getByTestId('item-edit-dialog')).toHaveCount(0);
  await expect(page.getByTestId('app-dialog')).toHaveCount(0);
  await expect(page.getByTestId('item-detail-name')).toHaveText('Desk lamp');
  expect(writes).toEqual([]);
});

test('keeps the editor open while a save runs', async ({ page }) => {
  const lamp = makeApiItem('Desk lamp');
  await mockStoredItem(page, lamp);
  const { promise: released, resolve: release } = Promise.withResolvers<void>();
  // Registered after mockStoredItem, so Playwright tries it first.
  await page.route(`**/api/items/${lamp.id}`, async (route) => {
    if (route.request().method() === 'PUT') await released;
    return route.fallback();
  });
  await page.goto(`/item/${lamp.id}`);
  await page.getByTestId('item-detail-edit-button').click();
  await page.getByTestId('item-edit-name-input').fill('Reading lamp');
  await page.getByTestId('item-edit-save-button').click();
  await expect(page.getByTestId('item-edit-save-button')).toBeDisabled();

  await page.keyboard.press('Escape');

  await expect(page.getByTestId('app-dialog')).toHaveCount(0);
  await expect(page.getByTestId('item-edit-dialog')).toBeVisible();
  release();
  await expect(page.getByTestId('item-edit-dialog')).toHaveCount(0);
  await expect(page.getByTestId('item-detail-name')).toHaveText('Reading lamp');
});

test('deletes the item only after the confirmation, and closes the dialog', async ({ page }) => {
  const lamp = makeApiItem('Desk lamp');
  const writes = await mockStoredItem(page, lamp);
  await page.goto(`/item/${lamp.id}`);
  const dialog = page.getByTestId('item-dialog');
  await expect(dialog.getByTestId('item-detail-name')).toHaveText('Desk lamp');

  await dialog.getByTestId('delete-item-button').click();
  await expect(page.getByTestId('app-dialog-title')).toHaveText('Delete item?');
  await page.getByTestId('app-dialog-cancel-button').click();

  await expect(dialog.getByTestId('item-detail-name')).toHaveText('Desk lamp');
  expect(writes).toEqual([]);

  await dialog.getByTestId('delete-item-button').click();
  await page.getByTestId('app-dialog-confirm-button').click();

  await expect(dialog).toHaveCount(0);
  await expect(page).toHaveURL('/');
  expect(writes).toEqual([{ method: 'DELETE', path: `/api/items/${lamp.id}`, json: null }]);
});

test('adds a rotated photo to an item that has none', async ({ page }) => {
  const lamp = makeApiItem('Desk lamp');
  const writes = await mockStoredItem(page, lamp);
  const checks = await mockPhotoCheck(page, [{ json: PHOTO_ACCEPTED }]);
  await page.goto(`/item/${lamp.id}`);
  await expect(page.getByTestId('item-detail-name')).toHaveText('Desk lamp');

  await page.getByTestId('item-detail-photo-button').click();
  await expect(page.getByTestId('photo-modal-save-button')).toBeDisabled();
  await uploadPhoto(page, page.getByTestId('photo-modal-capture-button'), DEMO_PHOTO);
  const draft = page.getByRole('dialog', { name: 'Desk lamp photo' }).getByRole('img');
  const draftSize = () =>
    draft.evaluate((image: HTMLImageElement) => [image.naturalWidth, image.naturalHeight]);
  // The demo photo is wider than it is high.
  await expect.poll(draftSize).toEqual([310, 297]);
  await expect(page.getByTestId('photo-modal-check-cost')).toHaveText('Privacy check 0.009 ¢');
  await page.getByTestId('photo-modal-rotate-right-button').click();
  await expect.poll(draftSize).toEqual([297, 310]);
  await page.getByTestId('photo-modal-save-button').click();

  await expect(page.getByTestId('photo-modal-save-button')).toHaveCount(0);
  await expect(page.getByTestId('item-detail-photo')).toBeVisible();
  // A stored item gets its photo first, so that a failed upload leaves the item as it was.
  expect(writes.map(({ method, path }) => `${method} ${path}`)).toEqual([
    `PUT /api/items/${lamp.id}/photo`,
    `PUT /api/items/${lamp.id}`,
  ]);
  // The new photo was checked once, before the rotation, which adds nothing to it.
  expect(checks).toHaveLength(1);
  const multipart = checks[0]?.postDataBuffer()?.toString('latin1') ?? '';
  expect(multipart).toContain('name="image"');
  expect(multipart).toContain('Content-Type: image/jpeg');
});

test('keeps no photo that the privacy check turns away', async ({ page }) => {
  const lamp = makeApiItem('Desk lamp');
  const writes = await mockStoredItem(page, lamp);
  const rejection: ErrorResponse = {
    error: {
      code: 'personal_data',
      message: 'Developer text that the UI never shows.',
      categories: ['face', 'address'],
    },
    usage: PHOTO_ACCEPTED.usage,
  };
  await mockPhotoCheck(page, [{ status: 422, json: rejection }]);
  await page.goto(`/item/${lamp.id}`);
  await expect(page.getByTestId('item-detail-name')).toHaveText('Desk lamp');

  await page.getByTestId('item-detail-photo-button').click();
  await uploadPhoto(page, page.getByTestId('photo-modal-capture-button'), DEMO_PHOTO);

  await expect(page.getByTestId('app-dialog-title')).toHaveText('Photo not accepted');
  await expect(page.getByTestId('app-dialog-message')).toHaveText(
    'This photo shows personal data: a face and an address. Retake it with nothing personal in ' +
      'view, the background and reflections included.',
  );
  await page.getByTestId('app-dialog-confirm-button').click();
  const editor = page.getByRole('dialog', { name: 'Desk lamp photo' });
  await expect(editor.getByText('No photo yet')).toBeVisible();
  await expect(page.getByTestId('photo-modal-save-button')).toBeDisabled();
  expect(writes).toEqual([]);
});

test('checks the same photo again after a failed check', async ({ page }) => {
  const lamp = makeApiItem('Desk lamp');
  await mockStoredItem(page, lamp);
  const timeout: ErrorResponse = {
    error: { code: 'provider_timeout', message: 'Developer text that the UI never shows.' },
    usage: null,
  };
  const checks = await mockPhotoCheck(page, [
    { status: 504, json: timeout },
    { json: PHOTO_ACCEPTED },
  ]);
  await page.goto(`/item/${lamp.id}`);
  await expect(page.getByTestId('item-detail-name')).toHaveText('Desk lamp');

  await page.getByTestId('item-detail-photo-button').click();
  await uploadPhoto(page, page.getByTestId('photo-modal-capture-button'), DEMO_PHOTO);

  await expect(page.getByTestId('app-dialog-title')).toHaveText('Photo not checked');
  await expect(page.getByTestId('app-dialog-message')).toHaveText(
    "The photo couldn't be checked for personal data. Try again.",
  );
  // Until the check passes, the editor keeps the photo it had. The alert hides the editor from
  // the accessibility tree, so the text is found on the page.
  await expect(page.getByText('No photo yet')).toBeVisible();
  await page.getByTestId('app-dialog-confirm-button').click();

  await expect(page.getByTestId('photo-modal-save-button')).toBeEnabled();
  await expect(
    page.getByRole('dialog', { name: 'Desk lamp photo' }).getByRole('img'),
  ).toBeVisible();
  expect(checks).toHaveLength(2);
  expect(sentPhoto(checks[1])).toBe(sentPhoto(checks[0]));
  expect(sentPhoto(checks[0]).length).toBeGreaterThan(1000);
});
