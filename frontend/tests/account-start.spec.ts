import { randomBytes } from 'node:crypto';
import { expect, type Page, type Route, test } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import { mockEmptyConversation } from './utils/assistant-utils';
import {
  makeSignInSecret,
  sentSignIn,
  signInCookieHeader,
  storeSignIn,
} from './utils/account-utils';
import { mockVersion } from './utils/version-utils';

type AccountResponse = components['schemas']['AccountResponse'];
type CreateAccountRequest = components['schemas']['CreateAccountRequest'];
type ErrorCode = components['schemas']['ErrorDetail']['code'];
type ErrorResponse = components['schemas']['ErrorResponse'];
type ItemListResponse = components['schemas']['ItemListResponse'];
type PasskeyList = components['schemas']['PasskeyList'];
type PasskeyRegistrationOptions = components['schemas']['PasskeyRegistrationOptions'];
type PasskeyResponse = components['schemas']['PasskeyResponse'];
type PasswordResetRequest = components['schemas']['PasswordResetRequest'];
type Profile = components['schemas']['Profile'];
type RegisterPasskeyRequest = components['schemas']['RegisterPasskeyRequest'];
type SignInOptions = components['schemas']['SignInOptions'];
type SignInRequest = components['schemas']['SignInRequest'];
type SignInResponse = components['schemas']['SignInResponse'];
type UsageResponse = components['schemas']['UsageResponse'];

const CREATED_AT = Date.UTC(2026, 8, 24, 12);
const NAME = 'Sam';
const PASSWORD = 'a long pass phrase';

const apiError = (code: ErrorCode): ErrorResponse => ({
  error: { code, message: 'Developer text that the UI never shows.' },
  usage: null,
});

/** A sign-in's answer, which carries its secret in the cookie that it sets, and no body holds. */
const signedIn = (secret: string) => ({
  status: 201,
  json: { expiresAt: Date.now() + 30 * 24 * 60 * 60 * 1000 } satisfies SignInResponse,
  headers: signInCookieHeader(secret),
});

/**
 * Answer the reads of Settings, GET /api/accounts/me, /api/usage, /api/profile and
 * /api/passkeys, for the sign-in cookie of `secret`, and 401 for any other secret, and the
 * version, which needs no sign-in. The profile holds one note, and the passkeys are `passkeys` as
 * they are at each read.
 */
const mockAccount = async (
  page: Page,
  secret: string,
  passkeys: PasskeyResponse[] = [],
  signedInBy: AccountResponse['signedInBy'] = 'password',
): Promise<void> => {
  const account: AccountResponse = {
    createdAt: CREATED_AT,
    itemCount: 3,
    name: NAME,
    signedInBy,
    chatMode: 'quick',
  };
  const usage: UsageResponse = {
    requestCount: 0,
    totalTokens: 0,
    totalCents: 0,
    firstRequestAt: null,
    lastRequestAt: null,
    transcription: { requestCount: 0, totalTokens: 0, totalCents: 0 },
  };
  const profile: Profile = {
    notes: [
      { text: 'I cycle to work.', source: 'user', relatedItemId: null, createdAt: CREATED_AT },
    ],
  };
  const answer = async (
    route: Route,
    json: AccountResponse | UsageResponse | Profile | PasskeyList,
  ) =>
    (await sentSignIn(route.request())) === secret
      ? route.fulfill({ json })
      : route.fulfill({ status: 401, json: apiError('unauthorized') });
  await page.route('**/api/accounts/me', (route) => answer(route, account));
  await page.route('**/api/usage', (route) => answer(route, usage));
  await page.route('**/api/profile', (route) => answer(route, profile));
  await page.route('**/api/passkeys', (route) => answer(route, { passkeys: [...passkeys] }));
  await mockVersion(page);
};

/**
 * Answer the requests of `path` in turn with `answers`, a status, a body and headers, keeping
 * each one's body, its Authorization header and the secret of its sign-in cookie, and call
 * `onAnswer` with each one's count before it is answered.
 */
const answerInTurn = async (
  page: Page,
  path: string,
  method: string,
  answers: { status: number; json?: unknown; headers?: Record<string, string> }[],
  onAnswer: (count: number) => void = () => undefined,
) => {
  const requests: {
    body: unknown;
    authorization: string | undefined;
    signIn: string | null;
  }[] = [];
  await page.route(`**${path}`, async (route) => {
    const request = route.request();
    if (request.method() !== method) return route.fallback();
    requests.push({
      body: request.postDataJSON(),
      authorization: request.headers().authorization,
      signIn: await sentSignIn(request),
    });
    onAnswer(requests.length);
    const { status, json, headers } = answers[Math.min(requests.length, answers.length) - 1];
    return route.fulfill({ status, json, headers });
  });
  return requests;
};

/** What the app stored on the device, as zustand's persist middleware wrote it. */
const storedState = (page: Page) => page.evaluate(() => localStorage.getItem('user-storage') ?? '');

/** The sign-in that the app stored, or null. */
const storedSignIn = async (page: Page): Promise<unknown> =>
  JSON.parse((await storedState(page)) || 'null')?.state?.signIn ?? null;

const base64Url = (bytes: Buffer): string => bytes.toString('base64url');

/**
 * Give the page Chromium's virtual authenticator, a platform authenticator with resident keys and
 * user verification, which keeps the passkeys it makes for the test.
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
      automaticPresenceSimulation: true,
    },
  });
};

/** The options of adding a passkey for the user handle `userId`, as the server makes them. */
const passkeyOptions = (userId: string): PasskeyRegistrationOptions => ({
  creation: {
    rp: { id: 'localhost', name: 'Loot Explorer' },
    user: { id: userId, name: NAME, displayName: NAME },
    challenge: base64Url(randomBytes(32)),
    pubKeyCredParams: [
      { type: 'public-key', alg: -7 },
      { type: 'public-key', alg: -257 },
    ],
    authenticatorSelection: { residentKey: 'required', userVerification: 'required' },
    timeout: 300000,
    attestation: 'none',
  },
});

/** The options of a ceremony with any passkey of the site: a sign-in, or a password's reset. */
const assertionOptions = (): SignInOptions => ({
  request: {
    challenge: base64Url(randomBytes(32)),
    timeout: 300000,
    rpId: 'localhost',
    userVerification: 'required',
  },
});

const fillNewCatalog = async (page: Page, name: string, password: string, again = password) => {
  await page.getByTestId('account-new-name-input').fill(name);
  await page.getByTestId('account-new-password-input').fill(password);
  await page.getByTestId('account-new-password-again-input').fill(again);
  await page.getByTestId('account-new-catalog-button').click();
};

/**
 * Pass by the passkey's offer after a creation, where the browser can make passkeys: Chromium and
 * WebKit on macOS can, and WebKit on Linux, which CI runs, cannot, so no offer comes there.
 */
const passOfferBy = async (page: Page) => {
  const canMakePasskeys = await page.evaluate(
    () =>
      typeof window.PublicKeyCredential !== 'undefined' &&
      typeof navigator.credentials?.create === 'function',
  );
  if (canMakePasskeys) await page.getByTestId('account-passkey-offer-skip-button').click();
};

const signIn = async (page: Page, name: string, password: string) => {
  await page.getByTestId('account-sign-in-name-input').fill(name);
  await page.getByTestId('account-sign-in-password-input').fill(password);
  await page.getByTestId('account-sign-in-button').click();
};

test.beforeEach(async ({ page }) => {
  // The chat on the home page reads the catalog for the thumbnails of the cited items.
  const catalog: ItemListResponse = { items: [] };
  await page.route('**/api/items', (route) => route.fulfill({ json: catalog }));
  await mockEmptyConversation(page);
});

test('creates a catalog with a name and a password, and opens it signed in', async ({ page }) => {
  const secret = makeSignInSecret();
  const creations = await answerInTurn(page, '/api/accounts', 'POST', [signedIn(secret)]);
  await mockAccount(page, secret);
  const sentRequest = page.waitForRequest('**/api/accounts');

  await page.goto('/');
  await page.getByTestId('account-create-button').click();
  await expect(page.getByTestId('account-new-password-input')).toHaveAttribute(
    'autocomplete',
    'new-password',
  );
  await fillNewCatalog(page, `  ${NAME} `, ` ${PASSWORD} `);
  await passOfferBy(page);

  await expect(page.getByTestId('assistant-input')).toBeVisible();
  const request = await sentRequest;
  expect(await request.headerValue('x-requested-with')).toBe('loot-explorer');
  expect(await request.headerValue('authorization')).toBeNull();
  // The name trimmed, and the password as it was typed.
  expect(creations.map(({ body }) => body)).toEqual([
    { name: NAME, password: ` ${PASSWORD} ` } satisfies CreateAccountRequest,
  ]);

  await page.goto('/settings');
  await expect(page.getByTestId('settings-account-name')).toHaveText(NAME);
  await expect(page.getByTestId('settings-account-item-count')).toHaveText('3 things');
});

test('checks a new catalog before it sends it, and says when the name is taken', async ({
  page,
}) => {
  const creations = await answerInTurn(page, '/api/accounts', 'POST', [
    { status: 409, json: apiError('name_taken') },
  ]);
  const form = page.getByTestId('account-new-catalog-form');

  await page.goto('/');
  await page.getByTestId('account-create-button').click();
  await fillNewCatalog(page, 'Al', 'too short');

  await expect(form).toContainText('A name has 3 to 40 characters.');
  await expect(form).toContainText('A password has 12 to 128 characters.');
  await fillNewCatalog(page, NAME, PASSWORD, `${PASSWORD}!`);
  await expect(form).toContainText("The two passwords don't match.");
  expect(creations).toEqual([]);

  await fillNewCatalog(page, NAME, PASSWORD);

  await expect(form).toContainText('Another catalog has this name.');
  expect(creations).toHaveLength(1);
});

test("asks for the server's sign-up password, and says when the server creates no more", async ({
  page,
}) => {
  const secret = makeSignInSecret();
  const creations = await answerInTurn(page, '/api/accounts', 'POST', [
    { status: 403, json: apiError('invalid_signup_password') },
    { status: 403, json: apiError('invalid_signup_password') },
    signedIn(secret),
  ]);
  await mockAccount(page, secret);
  const signupPassword = page.getByTestId('account-signup-password-input');

  await page.goto('/');
  await page.getByTestId('account-create-button').click();
  await fillNewCatalog(page, NAME, PASSWORD);
  await expect(signupPassword).toBeFocused();
  await signupPassword.fill('wrong one');
  await page.getByTestId('account-new-catalog-button').click();
  await expect(page.getByTestId('account-new-catalog-form')).toContainText(
    "This isn't the server's sign-up password.",
  );
  await signupPassword.fill(' the right one ');
  await page.getByTestId('account-new-catalog-button').click();
  await passOfferBy(page);

  await expect(page.getByTestId('assistant-input')).toBeVisible();
  expect(creations.map(({ body }) => (body as CreateAccountRequest).signupPassword)).toEqual([
    undefined,
    'wrong one',
    'the right one',
  ]);
});

test('says when the server holds its catalog and creates no more', async ({ page }) => {
  await answerInTurn(page, '/api/accounts', 'POST', [
    { status: 403, json: apiError('signup_closed') },
  ]);

  await page.goto('/');
  await page.getByTestId('account-create-button').click();
  await fillNewCatalog(page, NAME, PASSWORD);

  await expect(page.getByTestId('account-new-catalog-error')).toHaveText(
    'This Loot Explorer server already holds its catalog and creates no more. Sign in to it instead.',
  );
  await page.getByTestId('account-new-catalog-back-button').click();
  await expect(page.getByTestId('account-sign-in-form')).toBeVisible();
});

test('signs in with the name and the password, after a wrong one and too many', async ({
  page,
}) => {
  const secret = makeSignInSecret();
  const signIns = await answerInTurn(page, '/api/sign-ins/password', 'POST', [
    { status: 401, json: apiError('unauthorized') },
    { status: 429, json: apiError('rate_limited') },
    signedIn(secret),
  ]);
  await mockAccount(page, secret);
  const error = page.getByTestId('account-sign-in-error');

  await page.goto('/');
  await expect(page.getByTestId('account-sign-in-password-input')).toHaveAttribute(
    'autocomplete',
    'current-password',
  );
  await signIn(page, NAME, 'a wrong pass phrase');
  await expect(error).toHaveText("The name or the password isn't right.");
  await signIn(page, NAME, 'another wrong one');
  await expect(error).toHaveText(
    'Too many wrong passwords in a row. Wait a few minutes and try again.',
  );
  await signIn(page, ` ${NAME} `, PASSWORD);

  await expect(page.getByTestId('assistant-input')).toBeVisible();
  expect(signIns.map(({ body }) => body)).toEqual([
    { name: NAME, password: 'a wrong pass phrase' },
    { name: NAME, password: 'another wrong one' },
    { name: NAME, password: PASSWORD },
  ]);
  expect(signIns.every(({ authorization }) => authorization === undefined)).toBe(true);
  // The cookie signs every request in from now on, and the app holds no secret: no request of
  // its own carries one, and the device's storage keeps only that it is signed in.
  const sentRequest = page.waitForRequest('**/api/accounts/me');
  await page.goto('/settings');
  await expect(page.getByTestId('settings-account-name')).toHaveText(NAME);
  const request = await sentRequest;
  expect(await request.headerValue('authorization')).toBeNull();
  expect(await sentSignIn(request)).toBe(secret);
  expect(await storedState(page)).not.toContain(secret);
  expect(await storedSignIn(page)).toEqual({
    id: expect.any(String),
    expiresAt: expect.any(Number),
  });
  expect(await page.evaluate(() => document.cookie)).toBe('');
});

test('adds a passkey with the password, after a wrong one, and signs in with it', async ({
  page,
  browserName,
}) => {
  test.skip(browserName !== 'chromium', "Chromium's virtual authenticator, over CDP");
  await addVirtualAuthenticator(page);
  const secret = makeSignInSecret();
  await storeSignIn(page, secret);
  const passkeys: PasskeyResponse[] = [];
  await mockAccount(page, secret, passkeys);
  const userId = base64Url(randomBytes(16));
  await page.route('**/api/passkeys/options', (route) =>
    route.fulfill({ json: passkeyOptions(userId) }),
  );
  const added: PasskeyResponse = {
    id: 'passkey-1',
    label: 'This Mac',
    createdAt: CREATED_AT,
    lastUsedAt: null,
  };
  // Registered after mockAccount, so Playwright tries it first, and it passes the reads on.
  const registrations = await answerInTurn(
    page,
    '/api/passkeys',
    'POST',
    [
      { status: 403, json: apiError('invalid_password') },
      { status: 201, json: added },
    ],
    (count) => {
      if (count === 2) passkeys.push(added);
    },
  );
  const dialog = page.getByTestId('password-dialog');

  await page.goto('/settings');
  await expect(page.getByTestId('settings-passkeys-empty')).toBeVisible();
  await page.getByTestId('settings-passkey-name-input').fill(' This Mac ');
  await page.getByTestId('settings-passkey-add-button').click();
  await page.getByTestId('password-dialog-input').fill('a wrong pass phrase');
  await page.getByTestId('password-dialog-confirm-button').click();
  await expect(dialog).toContainText("This isn't the catalog's password.");
  await page.getByTestId('password-dialog-input').fill(PASSWORD);
  await page.getByTestId('password-dialog-confirm-button').click();

  await expect(dialog).toHaveCount(0);
  await expect(page.getByTestId('settings-passkey-label')).toHaveText(['This Mac']);
  const [first, second] = registrations.map(({ body }) => body as RegisterPasskeyRequest);
  expect(first).toMatchObject({ label: 'This Mac', password: 'a wrong pass phrase' });
  // The same passkey goes again with the right password.
  expect(second).toEqual({ ...first, password: PASSWORD });
  expect(first.registration).toMatchObject({
    response: { clientDataJSON: expect.any(String), attestationObject: expect.any(String) },
    clientExtensionResults: {},
  });

  await page.route('**/api/sign-ins/current', (route) => route.fulfill({ status: 204 }));
  await page.getByTestId('settings-sign-out-button').click();
  await expect(page.getByTestId('account-sign-in-form')).toBeVisible();
  expect(await storedSignIn(page)).toBeNull();

  const next = makeSignInSecret();
  await page.route('**/api/sign-ins/options', (route) =>
    route.fulfill({ json: assertionOptions() }),
  );
  const signIns = await answerInTurn(page, '/api/sign-ins', 'POST', [signedIn(next)]);
  await mockAccount(page, next, passkeys, 'passkey');

  await page.getByTestId('account-passkey-button').click();

  await expect(page.getByTestId('settings-account-name')).toHaveText(NAME);
  const { assertion } = signIns[0].body as SignInRequest;
  expect(assertion).toMatchObject({
    rawId: first.registration.rawId,
    response: { signature: expect.any(String), userHandle: userId },
  });
  expect(signIns[0].authorization).toBeUndefined();
});

test('offers a passkey to a new catalog, and sets a new password with it once forgotten', async ({
  page,
  browserName,
}) => {
  test.skip(browserName !== 'chromium', "Chromium's virtual authenticator, over CDP");
  await addVirtualAuthenticator(page);
  const secret = makeSignInSecret();
  await answerInTurn(page, '/api/accounts', 'POST', [signedIn(secret)]);
  const passkeys: PasskeyResponse[] = [];
  await mockAccount(page, secret, passkeys);
  const userId = base64Url(randomBytes(16));
  await page.route('**/api/passkeys/options', (route) =>
    route.fulfill({ json: passkeyOptions(userId) }),
  );
  const added: PasskeyResponse = {
    id: 'passkey-1',
    label: 'Work laptop',
    createdAt: CREATED_AT,
    lastUsedAt: null,
  };
  const registrations = await answerInTurn(
    page,
    '/api/passkeys',
    'POST',
    [{ status: 201, json: added }],
    () => passkeys.push(added),
  );

  await page.goto('/');
  await page.getByTestId('account-create-button').click();
  await fillNewCatalog(page, NAME, PASSWORD);
  await page.getByTestId('account-passkey-offer-label-input').fill(' Work laptop ');
  await page.getByTestId('account-passkey-offer-add-button').click();

  await expect(page.getByTestId('assistant-input')).toBeVisible();
  // The password just typed confirms the passkey, as Settings asks for it.
  const [registration] = registrations.map(({ body }) => body as RegisterPasskeyRequest);
  expect(registration).toMatchObject({ label: 'Work laptop', password: PASSWORD });

  await page.goto('/settings');
  await expect(page.getByTestId('settings-passkey-label')).toHaveText(['Work laptop']);
  await page.route('**/api/sign-ins/current', (route) => route.fulfill({ status: 204 }));
  await page.getByTestId('settings-sign-out-button').click();
  await expect(page.getByTestId('account-sign-in-form')).toBeVisible();

  const next = makeSignInSecret();
  await page.route('**/api/password-resets/options', (route) =>
    route.fulfill({ json: assertionOptions() }),
  );
  const resets = await answerInTurn(page, '/api/password-resets', 'POST', [
    { status: 401, json: apiError('unauthorized') },
    signedIn(next),
  ]);
  await mockAccount(page, next, passkeys, 'passkey');
  const newPassword = 'a new pass phrase';

  await page.getByTestId('account-forgot-password-button').click();
  await page.getByTestId('account-reset-password-input').fill(newPassword);
  await page.getByTestId('account-reset-password-again-input').fill('another pass phrase');
  await page.getByTestId('account-reset-button').click();
  await expect(page.getByTestId('account-reset-form')).toContainText(
    "The two passwords don't match.",
  );
  expect(resets).toHaveLength(0);
  await page.getByTestId('account-reset-password-again-input').fill(newPassword);
  await page.getByTestId('account-reset-button').click();
  await expect(page.getByTestId('account-reset-error')).toContainText(
    "The server doesn't know this passkey.",
  );
  await page.getByTestId('account-reset-button').click();

  // The catalog opens where the device signed out, in Settings.
  await expect(page.getByTestId('settings-account-name')).toHaveText(NAME);
  const { assertion, newPassword: sent } = resets[1].body as PasswordResetRequest;
  expect(sent).toBe(newPassword);
  expect(assertion).toMatchObject({
    rawId: registration.registration.rawId,
    response: { signature: expect.any(String), userHandle: userId },
  });
  expect(resets.map(({ authorization }) => authorization)).toEqual([undefined, undefined]);
});

test('changes the password, confirmed by the current one', async ({ page }) => {
  const secret = makeSignInSecret();
  await storeSignIn(page, secret);
  await mockAccount(page, secret);
  const changes = await answerInTurn(page, '/api/accounts/me/password', 'PUT', [
    { status: 403, json: apiError('invalid_password') },
    { status: 204 },
  ]);
  const form = page.getByTestId('settings-change-password-form');
  const save = () => page.getByTestId('settings-change-password-save-button').click();

  await page.goto('/settings');
  await page.getByTestId('settings-change-password-button').click();
  await page.getByTestId('settings-current-password-input').fill('a wrong pass phrase');
  await page.getByTestId('settings-new-password-input').fill('a new pass phrase');
  await page.getByTestId('settings-new-password-again-input').fill('a new pass phrase!');
  await save();
  await expect(form).toContainText("The two passwords don't match.");
  expect(changes).toEqual([]);

  await page.getByTestId('settings-new-password-again-input').fill('a new pass phrase');
  await save();
  await expect(form).toContainText("This isn't the catalog's password.");
  await page.getByTestId('settings-current-password-input').fill(PASSWORD);
  await save();

  await expect(page.getByTestId('settings-password-changed')).toBeVisible();
  expect(changes.map(({ body }) => body)).toEqual([
    { password: 'a wrong pass phrase', newPassword: 'a new pass phrase' },
    { password: PASSWORD, newPassword: 'a new pass phrase' },
  ]);
  // This device stays signed in.
  expect(await storedSignIn(page)).not.toBeNull();
});

test('deletes the catalog with its password, after a wrong one and a failure', async ({ page }) => {
  const secret = makeSignInSecret();
  await storeSignIn(page, secret);
  await mockAccount(page, secret);
  // Registered after mockAccount, so Playwright tries it first, and it passes the reads on. The
  // second deletion fails as one does while the database is down, and changes nothing.
  const deletions = await answerInTurn(page, '/api/accounts/me', 'DELETE', [
    { status: 403, json: apiError('invalid_password') },
    { status: 500 },
    { status: 204 },
  ]);
  const dialog = page.getByTestId('password-dialog');
  const confirm = async (password: string) => {
    await page.getByTestId('password-dialog-input').fill(password);
    await page.getByTestId('password-dialog-confirm-button').click();
  };

  await page.goto('/settings');
  await page.getByTestId('settings-delete-account-button').click();
  await expect(page.getByTestId('password-dialog-message')).toContainText('3 things');
  await confirm('a wrong pass phrase');
  await expect(dialog).toContainText("This isn't the catalog's password.");
  await confirm(PASSWORD);
  await expect(dialog).toContainText('The catalog could not be deleted. Please try again.');
  expect(await storedSignIn(page)).not.toBeNull();
  await confirm(PASSWORD);

  await expect(page.getByTestId('account-sign-in-form')).toBeVisible();
  expect(deletions.map(({ body }) => body)).toEqual([
    { password: 'a wrong pass phrase' },
    { password: PASSWORD },
    { password: PASSWORD },
  ]);
  expect(deletions.every(({ signIn }) => signIn === secret)).toBe(true);
  // Read in place: a reload would store the sign-in again.
  expect(await storedSignIn(page)).toBeNull();
});

test('signs out everywhere, this device too', async ({ page }) => {
  const secret = makeSignInSecret();
  await storeSignIn(page, secret);
  await mockAccount(page, secret);
  const endings = await answerInTurn(page, '/api/sign-ins', 'DELETE', [{ status: 204 }]);

  await page.goto('/settings');
  await page.getByTestId('settings-sign-out-everywhere-button').click();
  await page.getByTestId('app-dialog-confirm-button').click();

  await expect(page.getByTestId('account-sign-in-form')).toBeVisible();
  await expect(page).toHaveURL('/');
  expect(endings).toHaveLength(1);
  expect(await storedSignIn(page)).toBeNull();
});

test('saves the notes about the person from Settings', async ({ page }) => {
  const secret = makeSignInSecret();
  await storeSignIn(page, secret);
  await mockAccount(page, secret);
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

test('brings back the start screen when the server rejects the stored sign-in', async ({
  page,
}) => {
  await storeSignIn(page, makeSignInSecret());
  await mockVersion(page);
  for (const url of ['**/api/accounts/me', '**/api/usage', '**/api/profile', '**/api/passkeys']) {
    await page.route(url, (route) =>
      route.fulfill({ status: 401, json: apiError('unauthorized') }),
    );
  }

  await page.goto('/settings');

  await expect(page.getByTestId('account-rejected-notice')).toContainText('Your sign-in expired');
  await expect(page.getByTestId('account-sign-in-form')).toBeVisible();
  // Read in place: a reload would store the sign-in again.
  expect(await storedSignIn(page)).toBeNull();
});

test('signs a device in again after the version that kept the secret, and deletes its pictures', async ({
  page,
}) => {
  const secret = makeSignInSecret();
  // What that version stored: the sign-in's secret beside the settings, and the pictures in Cache
  // Storage. Put in place from a file of the site, so that the app does not run before.
  await page.goto('/favicon.svg');
  await page.evaluate(async (value) => {
    localStorage.setItem(
      'user-storage',
      JSON.stringify({
        state: { signInSecret: value, theme: 'dark', showAiCosts: false },
        version: 16,
      }),
    );
    const pictures = await caches.open('loot-explorer-pictures');
    await pictures.put('/pictures/thumbnail/an-item/a-version', new Response('a picture'));
  }, secret);

  await page.goto('/');

  await expect(page.getByTestId('account-sign-in-form')).toBeVisible();
  await expect(page.getByTestId('account-rejected-notice')).toHaveCount(0);
  await expect(page.locator('html')).toContainClass('dark');
  await expect.poll(() => page.evaluate(() => caches.keys())).toEqual([]);
  expect(JSON.parse(await storedState(page))).toEqual({
    state: { signIn: null, theme: 'dark', showAiCosts: false },
    version: 17,
  });
});
