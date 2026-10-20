import { expect, type Page, type Route, test } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import { mockEmptyConversation } from './utils/assistant-utils';
import { makeToken, storeAccountToken } from './utils/account-utils';
import { mockNoTrials } from './utils/trial-utils';

type AccountResponse = components['schemas']['AccountResponse'];
type CreateAccountResponse = components['schemas']['CreateAccountResponse'];
type ErrorResponse = components['schemas']['ErrorResponse'];
type ItemListResponse = components['schemas']['ItemListResponse'];
type Profile = components['schemas']['Profile'];
type UpdateAccountRequest = components['schemas']['UpdateAccountRequest'];
type UsageResponse = components['schemas']['UsageResponse'];

const CREATED_AT = Date.UTC(2026, 8, 24, 12);
const UNAUTHORIZED: ErrorResponse = {
  error: { code: 'unauthorized', message: 'Developer text that the UI never shows.' },
  usage: null,
};

/**
 * Answer the reads of Settings, GET /api/accounts/me, /api/usage and /api/profile, for `token`,
 * and 401 for any other token. The profile holds one note.
 */
const mockAccount = async (page: Page, token: string): Promise<void> => {
  const account: AccountResponse = { createdAt: CREATED_AT, itemCount: 3, mcpEnabled: false };
  const usage: UsageResponse = {
    requestCount: 0,
    totalTokens: 0,
    totalCents: 0,
    firstRequestAt: null,
    lastRequestAt: null,
    transcription: { requestCount: 0, totalTokens: 0, totalCents: 0 },
    privacy: { requestCount: 0, totalTokens: 0, totalCents: 0 },
  };
  const profile: Profile = {
    notes: [
      { text: 'I cycle to work.', source: 'user', relatedItemId: null, createdAt: CREATED_AT },
    ],
  };
  const answer = (route: Route, json: AccountResponse | UsageResponse | Profile) =>
    route.request().headers().authorization === `Bearer ${token}`
      ? route.fulfill({ json })
      : route.fulfill({ status: 401, json: UNAUTHORIZED });
  await page.route('**/api/accounts/me', (route) => answer(route, account));
  await page.route('**/api/usage', (route) => answer(route, usage));
  await page.route('**/api/profile', (route) => answer(route, profile));
};

const mockAccountCreation = async (page: Page, token: string): Promise<void> => {
  const created: CreateAccountResponse = { token, createdAt: CREATED_AT };
  await page.route('**/api/accounts', (route) => route.fulfill({ status: 201, json: created }));
};

const enterToken = async (page: Page, token: string): Promise<void> => {
  await page.getByTestId('account-token-input').fill(token);
  await page.getByTestId('account-token-submit-button').click();
};

test.beforeEach(async ({ page }) => {
  // The chat on the home page reads the catalog for the thumbnails of the cited items.
  const catalog: ItemListResponse = { items: [] };
  await page.route('**/api/items', (route) => route.fulfill({ json: catalog }));
  await mockNoTrials(page);
  await mockEmptyConversation(page);
});

test('creates a catalog, and opens it once the user saved the token', async ({ page }) => {
  const token = makeToken();
  await mockAccountCreation(page, token);
  const sentRequest = page.waitForRequest('**/api/accounts');

  await page.goto('/');
  await page.getByTestId('account-create-button').click();

  const tokenInput = page.getByTestId('account-new-token-input');
  await expect(tokenInput).toHaveValue(token);
  await expect(tokenInput).toHaveAttribute('type', 'password');
  await expect(tokenInput).toHaveAttribute('autocomplete', 'new-password');
  await page.getByTestId('account-new-token-show-button').click();
  await expect(tokenInput).toHaveAttribute('type', 'text');

  const request = await sentRequest;
  expect(request.method()).toBe('POST');
  expect(await request.headerValue('x-requested-with')).toBe('loot-explorer');
  expect(await request.headerValue('authorization')).toBeNull();

  const continueButton = page.getByTestId('account-new-token-continue-button');
  await expect(continueButton).toBeDisabled();
  await page.getByTestId('account-new-token-saved-checkbox').click();
  await continueButton.click();

  await expect(page.getByTestId('assistant-input')).toBeVisible();
});

test('stores a new token before the user confirms saving it', async ({ page }) => {
  await mockAccountCreation(page, makeToken());

  await page.goto('/');
  await page.getByTestId('account-create-button').click();
  await expect(page.getByTestId('account-new-token-form')).toBeVisible();
  await page.reload();

  await expect(page.getByTestId('assistant-input')).toBeVisible();
});

test('opens the catalog of a token that the server knows', async ({ page }) => {
  const token = makeToken();
  await mockAccount(page, token);
  const sentRequest = page.waitForRequest('**/api/accounts/me');

  await page.goto('/');
  await page.getByTestId('account-have-token-button').click();
  await expect(page.getByTestId('account-token-input')).toHaveAttribute(
    'autocomplete',
    'current-password',
  );
  // Pasted with the whitespace around it.
  await enterToken(page, ` ${token}\n`);

  await expect(page.getByTestId('assistant-input')).toBeVisible();
  expect(await (await sentRequest).headerValue('authorization')).toBe(`Bearer ${token}`);

  await page.goto('/settings');
  await expect(page.getByTestId('settings-account-item-count')).toHaveText('3 things');
});

test('keeps the start screen for a malformed or unknown token', async ({ page }) => {
  await mockAccount(page, makeToken());
  const checkedTokens: string[] = [];
  page.on('request', (request) => {
    if (request.url().endsWith('/api/accounts/me')) {
      checkedTokens.push(request.headers().authorization ?? '');
    }
  });
  const form = page.getByTestId('account-token-form');

  await page.goto('/');
  await page.getByTestId('account-have-token-button').click();
  await enterToken(page, 'loot_123');

  await expect(form).toContainText("This isn't a Minifull token.");
  expect(checkedTokens).toEqual([]);

  const unknownToken = makeToken();
  await enterToken(page, unknownToken);

  await expect(form).toContainText("The server doesn't know this token.");
  expect(checkedTokens).toEqual([`Bearer ${unknownToken}`]);
  await page.reload();
  await expect(page.getByTestId('account-create-button')).toBeVisible();
});

test('deletes the catalog and comes back to the start screen', async ({ page }) => {
  const token = makeToken();
  await storeAccountToken(page, token);
  await mockAccount(page, token);
  // Registered after mockAccount, so Playwright tries it first, and it passes the reads on.
  await page.route('**/api/accounts/me', (route) =>
    route.request().method() === 'DELETE' ? route.fulfill({ status: 204 }) : route.fallback(),
  );
  const sentRequest = page.waitForRequest(
    (request) => request.method() === 'DELETE' && request.url().endsWith('/api/accounts/me'),
  );

  await page.goto('/settings');
  await page.getByTestId('settings-delete-account-button').click();
  await expect(page.getByTestId('app-dialog-message')).toContainText('3 things');
  await page.getByTestId('app-dialog-confirm-button').click();

  await expect(page.getByTestId('account-create-button')).toBeVisible();
  expect(await (await sentRequest).headerValue('authorization')).toBe(`Bearer ${token}`);
  // Read in place: a reload would store the token again.
  const stored = await page.evaluate(() => localStorage.getItem('user-storage') ?? '');
  expect(stored).not.toContain(token);
});

test('keeps the token after a failed deletion, so that a second try deletes the catalog', async ({
  page,
}) => {
  const token = makeToken();
  await storeAccountToken(page, token);
  await mockAccount(page, token);
  // The first deletion fails as one whose photos could not be removed does, after the rows.
  let deletions = 0;
  await page.route('**/api/accounts/me', (route) => {
    if (route.request().method() !== 'DELETE') return route.fallback();
    deletions += 1;
    return deletions === 1
      ? route.fulfill({ status: 500, contentType: 'text/plain', body: 'Internal Server Error' })
      : route.fulfill({ status: 204 });
  });
  const deleteCatalog = async () => {
    await page.getByTestId('settings-delete-account-button').click();
    await page.getByTestId('app-dialog-confirm-button').click();
  };

  await page.goto('/settings');
  await deleteCatalog();

  await expect(page.getByTestId('app-dialog-title')).toHaveText('Delete failed');
  await expect(page.getByTestId('app-dialog-message')).toHaveText(
    'The catalog could not be deleted. Please try again.',
  );
  await page.getByTestId('app-dialog-confirm-button').click();
  const stored = () => page.evaluate(() => localStorage.getItem('user-storage') ?? '');
  expect(await stored()).toContain(token);

  await deleteCatalog();

  await expect(page.getByTestId('account-create-button')).toBeVisible();
  expect(deletions).toBe(2);
  expect(await stored()).not.toContain(token);
});

test('switches the MCP server on from Settings and shows its address', async ({ page }) => {
  const token = makeToken();
  await storeAccountToken(page, token);
  await mockAccount(page, token);
  // Registered after mockAccount, so Playwright tries it first, and it passes the reads on. The
  // answer is the account with the switch as the request set it.
  await page.route('**/api/accounts/me', (route) => {
    if (route.request().method() !== 'PATCH') return route.fallback();
    const body = route.request().postDataJSON() as UpdateAccountRequest;
    const updated: AccountResponse = { createdAt: CREATED_AT, itemCount: 3, ...body };
    return route.fulfill({ json: updated });
  });
  const sentRequest = page.waitForRequest(
    (request) => request.method() === 'PATCH' && request.url().endsWith('/api/accounts/me'),
  );

  await page.goto('/settings');
  const checkbox = page.getByTestId('settings-mcp-checkbox');
  const address = page.getByTestId('settings-mcp-address-input');
  await expect(checkbox).not.toBeChecked();
  await expect(address).toBeHidden();
  await checkbox.click();

  const request = await sentRequest;
  expect(request.postDataJSON()).toEqual({ mcpEnabled: true });
  expect(await request.headerValue('authorization')).toBe(`Bearer ${token}`);
  await expect(checkbox).toBeChecked();
  // The dev server's own origin: the proxy passes /mcp to the backend.
  await expect(address).toHaveValue(`${new URL(page.url()).origin}/mcp`);
  await page.getByTestId('settings-mcp-address-copy-button').click();
  await expect(page.getByTestId('settings-mcp-address-copy-status')).toHaveText(
    /Copied\.|Selected\./,
  );

  await checkbox.click();

  await expect(checkbox).not.toBeChecked();
  await expect(address).toBeHidden();
});

test('saves the notes about the person from Settings', async ({ page }) => {
  const token = makeToken();
  await storeAccountToken(page, token);
  await mockAccount(page, token);
  // Registered after mockAccount, so Playwright tries it first, and it passes the read on. The
  // answer is the request's notes, each as old as the save.
  await page.route('**/api/profile', (route) => {
    if (route.request().method() !== 'PUT') return route.fallback();
    const input = route.request().postDataJSON() as components['schemas']['ProfileInput'];
    const saved: Profile = {
      notes: input.notes.map((note) => ({ ...note, createdAt: Date.UTC(2026, 9, 11, 12) })),
    };
    return route.fulfill({ json: saved });
  });
  const sentRequest = page.waitForRequest(
    (request) => request.method() === 'PUT' && request.url().endsWith('/api/profile'),
  );

  await page.goto('/settings');
  const saveButton = page.getByTestId('settings-profile-save-button');
  await expect(page.getByTestId('settings-profile-note-input-1')).toHaveValue('I cycle to work.');
  await expect(saveButton).toBeDisabled();
  await page.getByTestId('settings-profile-note-add-button').click();
  await page.getByTestId('settings-profile-note-input-2').fill('I swim on Mondays.');
  await saveButton.click();

  // The kept note as it was, without its time, and the new one as the user's.
  expect((await sentRequest).postDataJSON()).toEqual({
    notes: [
      { text: 'I cycle to work.', source: 'user', relatedItemId: null },
      { text: 'I swim on Mondays.', source: 'user', relatedItemId: null },
    ],
  });
  await expect(saveButton).toBeDisabled();
  await expect(page.getByTestId('settings-profile-note-input-2')).toHaveValue('I swim on Mondays.');
});

test('brings back the start screen when the server rejects the stored token', async ({ page }) => {
  const token = makeToken();
  await storeAccountToken(page, token);
  for (const url of ['**/api/accounts/me', '**/api/usage', '**/api/profile']) {
    await page.route(url, (route) => route.fulfill({ status: 401, json: UNAUTHORIZED }));
  }

  await page.goto('/settings');

  await expect(page.getByTestId('account-rejected-notice')).toBeVisible();
  await expect(page.getByTestId('account-token-input')).toHaveValue(token);
});
