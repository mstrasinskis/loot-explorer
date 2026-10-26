import { randomBytes } from 'node:crypto';
import { expect, type Page, type Route, test } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import { mockEmptyConversation } from './utils/assistant-utils';
import { makeToken, storeAccountToken } from './utils/account-utils';
import { mockNoTrials } from './utils/trial-utils';

type AccountResponse = components['schemas']['AccountResponse'];
type ConfirmationOptions = components['schemas']['ConfirmationOptions'];
type ConfirmedRequest = components['schemas']['ConfirmedRequest'];
type CreateAccountResponse = components['schemas']['CreateAccountResponse'];
type CreateAccountWithPasskeyRequest = components['schemas']['CreateAccountWithPasskeyRequest'];
type CreateAccountWithPasskeyResponse = components['schemas']['CreateAccountWithPasskeyResponse'];
type ErrorResponse = components['schemas']['ErrorResponse'];
type ItemListResponse = components['schemas']['ItemListResponse'];
type PasskeyList = components['schemas']['PasskeyList'];
type PasskeyRegistrationOptions = components['schemas']['PasskeyRegistrationOptions'];
type Profile = components['schemas']['Profile'];
type TokenResponse = components['schemas']['TokenResponse'];
type UsageResponse = components['schemas']['UsageResponse'];

const CREATED_AT = Date.UTC(2026, 8, 24, 12);
const UNAUTHORIZED: ErrorResponse = {
  error: { code: 'unauthorized', message: 'Developer text that the UI never shows.' },
  usage: null,
};

/**
 * Answer the reads of Settings, GET /api/accounts/me, /api/usage, /api/profile and
 * /api/passkeys, for `token`, and 401 for any other token. The profile holds one note. The account
 * is signed in by its token and has no passkey, unless `signedIn` says that a passkey signed it in,
 * with the passkeys and whether it has a token.
 */
const mockAccount = async (
  page: Page,
  token: string,
  signedIn: { hasToken: boolean; passkeys: PasskeyList['passkeys'] } | null = null,
): Promise<void> => {
  const account: AccountResponse = {
    createdAt: CREATED_AT,
    itemCount: 3,
    signedInBy: signedIn === null ? 'token' : 'passkey',
    hasToken: signedIn?.hasToken ?? true,
  };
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
  const passkeys: PasskeyList = { passkeys: signedIn?.passkeys ?? [] };
  const answer = (route: Route, json: AccountResponse | UsageResponse | Profile | PasskeyList) =>
    route.request().headers().authorization === `Bearer ${token}`
      ? route.fulfill({ json })
      : route.fulfill({ status: 401, json: UNAUTHORIZED });
  await page.route('**/api/accounts/me', (route) => answer(route, account));
  await page.route('**/api/usage', (route) => answer(route, usage));
  await page.route('**/api/profile', (route) => answer(route, profile));
  await page.route('**/api/passkeys', (route) => answer(route, passkeys));
};

const mockAccountCreation = async (page: Page, token: string): Promise<void> => {
  const created: CreateAccountResponse = { token, createdAt: CREATED_AT };
  await page.route('**/api/accounts', (route) => route.fulfill({ status: 201, json: created }));
};

const base64Url = (bytes: Buffer): string => bytes.toString('base64url');

/**
 * Give the page Chromium's virtual authenticator, a platform authenticator with resident keys,
 * user verification and the PRF extension, which keeps the passkeys it makes for the test.
 */
const addVirtualAuthenticator = async (page: Page): Promise<void> => {
  const client = await page.context().newCDPSession(page);
  await client.send('WebAuthn.enable');
  await client.send('WebAuthn.addVirtualAuthenticator', {
    options: {
      protocol: 'ctap2',
      transport: 'internal',
      hasResidentKey: true,
      hasUserVerification: true,
      isUserVerified: true,
      hasPrf: true,
      automaticPresenceSimulation: true,
    },
  });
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
  await page.getByTestId('account-create-token-button').click();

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
  await page.getByTestId('account-create-token-button').click();
  await expect(page.getByTestId('account-new-token-form')).toBeVisible();
  await page.reload();

  await expect(page.getByTestId('assistant-input')).toBeVisible();
});

test('creates a catalog with a passkey, opens it without a token, and confirms a backup token with the passkey', async ({
  page,
}) => {
  await addVirtualAuthenticator(page);
  const userId = base64Url(randomBytes(16));
  const options: PasskeyRegistrationOptions = {
    creation: {
      rp: { id: 'localhost', name: 'Minifull' },
      user: { id: userId, name: 'Minifull', displayName: 'Minifull' },
      challenge: base64Url(randomBytes(32)),
      pubKeyCredParams: [
        { type: 'public-key', alg: -7 },
        { type: 'public-key', alg: -257 },
      ],
      authenticatorSelection: { residentKey: 'required', userVerification: 'required' },
      timeout: 300000,
      attestation: 'none',
    },
    assertion: {
      challenge: base64Url(randomBytes(32)),
      timeout: 300000,
      rpId: 'localhost',
      userVerification: 'required',
    },
    prfSalt: base64Url(randomBytes(23)),
  };
  const secret = makeToken();
  const created: CreateAccountWithPasskeyResponse = {
    secret,
    expiresAt: CREATED_AT + 30 * 24 * 60 * 60 * 1000,
    createdAt: CREATED_AT,
  };
  await page.route('**/api/accounts/with-passkey/options', (route) =>
    route.fulfill({ json: options }),
  );
  await page.route('**/api/accounts/with-passkey', (route) =>
    route.fulfill({ status: 201, json: created }),
  );
  await mockAccount(page, secret, {
    hasToken: false,
    passkeys: [{ id: 'passkey-1', label: 'This device', createdAt: CREATED_AT, lastUsedAt: null }],
  });
  const sentRequest = page.waitForRequest((request) =>
    request.url().endsWith('/api/accounts/with-passkey'),
  );

  await page.goto('/');
  await page.getByTestId('account-create-button').click();
  await expect(page.getByTestId('account-device-name-input')).toHaveValue('This device');
  await page.getByTestId('account-create-passkey-button').click();

  await expect(page.getByTestId('assistant-input')).toBeVisible();
  const request = await sentRequest;
  expect(await request.headerValue('authorization')).toBeNull();
  const body = request.postDataJSON() as CreateAccountWithPasskeyRequest;
  expect(body).toMatchObject({
    label: 'This device',
    registration: {
      response: { clientDataJSON: expect.any(String), attestationObject: expect.any(String) },
    },
    assertion: { response: { signature: expect.any(String), userHandle: userId } },
  });
  expect(body).not.toHaveProperty('signupPassword');
  expect(Buffer.from(body.prf, 'base64url')).toHaveLength(32);

  await page.getByTestId('app-menu-button').click();
  await page.getByTestId('settings-link').click();
  await expect(page.getByTestId('settings-account-no-token-note')).toBeVisible();
  await expect(page.getByTestId('settings-account-token-input')).toHaveCount(0);
  await expect(page.getByTestId('settings-passkeys-last-key-note')).toBeVisible();
  await expect(page.getByTestId('settings-passkey-remove-button')).toBeDisabled();

  // The authenticator keeps the passkey that the creation made, which confirms the token.
  const credentialId = body.registration.rawId;
  const confirmationOptions: ConfirmationOptions = {
    request: {
      challenge: base64Url(randomBytes(32)),
      timeout: 300000,
      rpId: 'localhost',
      allowCredentials: [{ id: credentialId, type: 'public-key' }],
      userVerification: 'required',
    },
  };
  const backup: TokenResponse = { token: makeToken() };
  await page.route('**/api/passkeys/confirmations/options', (route) =>
    route.fulfill({ json: confirmationOptions }),
  );
  await page.route('**/api/accounts/me/token', (route) => route.fulfill({ json: backup }));
  const tokenRequest = page.waitForRequest((request) =>
    request.url().endsWith('/api/accounts/me/token'),
  );

  await page.getByTestId('settings-make-token-button').click();
  await expect(page.getByTestId('app-dialog-message')).toHaveText(
    "The token opens the catalog beside your passkeys, in any browser. You'll need to save it. Your passkey confirms it.",
  );
  await page.getByTestId('app-dialog-confirm-button').click();

  await expect(page.getByTestId('settings-new-token-input')).toHaveValue(backup.token);
  const sentToken = await tokenRequest;
  expect(sentToken.method()).toBe('POST');
  expect(await sentToken.headerValue('authorization')).toBe(`Bearer ${secret}`);
  expect((sentToken.postDataJSON() as ConfirmedRequest).confirmation).toMatchObject({
    rawId: credentialId,
    response: { signature: expect.any(String) },
  });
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
  const request = await sentRequest;
  expect(await request.headerValue('authorization')).toBe(`Bearer ${token}`);
  // The token needs no passkey's confirmation.
  expect(request.postData()).toBeNull();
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
  // The first deletion fails as one does while the database is down, and changes nothing.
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
  for (const url of ['**/api/accounts/me', '**/api/usage', '**/api/profile', '**/api/passkeys']) {
    await page.route(url, (route) => route.fulfill({ status: 401, json: UNAUTHORIZED }));
  }

  await page.goto('/settings');

  await expect(page.getByTestId('account-rejected-notice')).toBeVisible();
  await expect(page.getByTestId('account-token-input')).toHaveValue(token);
});
