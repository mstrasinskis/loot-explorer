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
import { installSoftwarePasskeys, softwarePasskeyIds } from './utils/passkey-utils';
import { mockVersion } from './utils/version-utils';

type AccountOptionsRequest = components['schemas']['AccountOptionsRequest'];
type AccountResponse = components['schemas']['AccountResponse'];
type CodeSignInRequest = components['schemas']['CodeSignInRequest'];
type CreateAccountRequest = components['schemas']['CreateAccountRequest'];
type ErrorCode = components['schemas']['ErrorDetail']['code'];
type ErrorResponse = components['schemas']['ErrorResponse'];
type ItemListResponse = components['schemas']['ItemListResponse'];
type OneTimeCodeResponse = components['schemas']['OneTimeCodeResponse'];
type PasskeyList = components['schemas']['PasskeyList'];
type PasskeyRegistrationOptions = components['schemas']['PasskeyRegistrationOptions'];
type PasskeyResponse = components['schemas']['PasskeyResponse'];
type Profile = components['schemas']['Profile'];
type RegisterPasskeyRequest = components['schemas']['RegisterPasskeyRequest'];
type SignInOptions = components['schemas']['SignInOptions'];
type SignInRequest = components['schemas']['SignInRequest'];
type SignInResponse = components['schemas']['SignInResponse'];
type UsageResponse = components['schemas']['UsageResponse'];

const CREATED_AT = Date.UTC(2026, 8, 24, 12);
const NAME = 'Sam';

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

/** A passkey of the account as the API lists it. */
const passkey = (id: string, label: string, backedUp = true): PasskeyResponse => ({
  id,
  label,
  backedUp,
  createdAt: CREATED_AT,
  lastUsedAt: null,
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
  passkeys: PasskeyResponse[] = [passkey('passkey-1', 'This Mac')],
): Promise<void> => {
  const account: AccountResponse = {
    createdAt: CREATED_AT,
    itemCount: 3,
    name: NAME,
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

/** The options of a new passkey for the user handle `userId`, as the server makes them. */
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

/** The options of a ceremony with a passkey of the site: a sign-in, or a confirmation. */
const assertionOptions = (): SignInOptions => ({
  request: {
    challenge: base64Url(randomBytes(32)),
    timeout: 300000,
    rpId: 'localhost',
    userVerification: 'required',
  },
});

/** The name that the app gives this device's passkey, from the kind of device of the project. */
const deviceName = (): string => (test.info().project.name === 'phone' ? 'iPhone' : 'Windows');

/** Give the software authenticator a passkey of the site, as one of the catalog's. */
const holdPasskey = (page: Page) =>
  page.evaluate(async () => {
    await navigator.credentials.create({
      publicKey: {
        rp: { id: 'localhost', name: 'Loot Explorer' },
        user: { id: new Uint8Array(16), name: 'Sam', displayName: 'Sam' },
        challenge: new Uint8Array(32),
        pubKeyCredParams: [{ type: 'public-key', alg: -7 }],
      },
    });
  });

/** Keep what the page tells the Signal API about passkeys that the server does not know. */
const watchSignals = (page: Page) =>
  page.addInitScript(() => {
    const signals: unknown[] = [];
    Object.assign(window, { signals });
    Object.defineProperty(window.PublicKeyCredential, 'signalUnknownCredential', {
      value: async (options: unknown) => {
        signals.push(options);
      },
      configurable: true,
    });
  });

const fillNewCatalog = async (page: Page, name: string) => {
  await page.getByTestId('account-new-name-input').fill(name);
  await page.getByTestId('account-new-catalog-button').click();
};

test.beforeEach(async ({ page }) => {
  // The chat on the home page reads the catalog for the thumbnails of the cited items.
  const catalog: ItemListResponse = { items: [] };
  await page.route('**/api/items', (route) => route.fulfill({ json: catalog }));
  await mockEmptyConversation(page);
  await installSoftwarePasskeys(page);
});

test('creates a catalog with its passkey, opens it signed in, and signs in with the passkey', async ({
  page,
}) => {
  const secret = makeSignInSecret();
  const userId = base64Url(randomBytes(16));
  const options = await answerInTurn(page, '/api/accounts/options', 'POST', [
    { status: 200, json: passkeyOptions(userId) },
  ]);
  const creations = await answerInTurn(page, '/api/accounts', 'POST', [signedIn(secret)]);
  await mockAccount(page, secret);
  const sentRequest = page.waitForRequest('**/api/accounts');

  await page.goto('/');
  await page.getByTestId('account-create-button').click();
  await fillNewCatalog(page, `  ${NAME} `);

  await expect(page.getByTestId('assistant-input')).toBeVisible();
  const request = await sentRequest;
  expect(await request.headerValue('x-requested-with')).toBe('loot-explorer');
  expect(await request.headerValue('authorization')).toBeNull();
  // The name trimmed, and no sign-up password before the server asks for one.
  expect(options.map(({ body }) => body)).toEqual([{ name: NAME } satisfies AccountOptionsRequest]);
  const [creation] = creations.map(({ body }) => body as CreateAccountRequest);
  const [made] = await softwarePasskeyIds(page);
  expect(creation).toEqual({
    label: deviceName(),
    registration: {
      id: made,
      rawId: made,
      type: 'public-key',
      response: {
        clientDataJSON: expect.any(String),
        attestationObject: expect.any(String),
        transports: ['internal', 'hybrid'],
      },
      clientExtensionResults: {},
      authenticatorAttachment: 'platform',
    },
  });
  // The cookie signs every request in from now on, and the app holds no secret: no request of
  // its own carries one, and the device's storage keeps only that it is signed in.
  const sentRead = page.waitForRequest('**/api/accounts/me');
  await page.goto('/settings');
  await expect(page.getByTestId('settings-account-name')).toHaveText(NAME);
  const read = await sentRead;
  expect(await read.headerValue('authorization')).toBeNull();
  expect(await sentSignIn(read)).toBe(secret);
  expect(await storedState(page)).not.toContain(secret);
  expect(await storedSignIn(page)).toEqual({
    id: expect.any(String),
    expiresAt: expect.any(Number),
  });
  expect(await page.evaluate(() => document.cookie)).toBe('');

  await page.route('**/api/sign-ins/current', (route) => route.fulfill({ status: 204 }));
  await page.getByTestId('settings-sign-out-button').click();
  await expect(page.getByTestId('account-sign-in-form')).toBeVisible();
  expect(await storedSignIn(page)).toBeNull();

  const next = makeSignInSecret();
  await page.route('**/api/sign-ins/options', (route) =>
    route.fulfill({ json: assertionOptions() }),
  );
  const signIns = await answerInTurn(page, '/api/sign-ins', 'POST', [
    { status: 401, json: apiError('unauthorized') },
    signedIn(next),
  ]);
  await mockAccount(page, next);

  await page.getByTestId('account-passkey-button').click();
  await expect(page.getByTestId('account-sign-in-error')).toContainText(
    "This server doesn't know this passkey.",
  );
  await page.getByTestId('account-passkey-button').click();

  // The catalog opens where the device signed out, in Settings.
  await expect(page.getByTestId('settings-account-name')).toHaveText(NAME);
  const { assertion } = signIns[1].body as SignInRequest;
  expect(assertion).toMatchObject({
    rawId: made,
    response: { signature: expect.any(String), userHandle: userId },
  });
  expect(signIns.map(({ authorization }) => authorization)).toEqual([undefined, undefined]);
});

test('checks the name before it asks for a passkey, and says when the name is taken', async ({
  page,
}) => {
  const options = await answerInTurn(page, '/api/accounts/options', 'POST', [
    { status: 409, json: apiError('name_taken') },
  ]);
  const form = page.getByTestId('account-new-catalog-form');

  await page.goto('/');
  await page.getByTestId('account-create-button').click();
  await fillNewCatalog(page, 'Al');

  await expect(form).toContainText('A name has 3 to 40 characters.');
  expect(options).toEqual([]);
  await fillNewCatalog(page, NAME);

  await expect(form).toContainText('Another catalog has this name.');
  expect(options).toHaveLength(1);
  // The server refused before the device made a passkey.
  expect(await softwarePasskeyIds(page)).toEqual([]);
});

test('says when the name was taken after the passkey was made, and has the device drop it', async ({
  page,
}) => {
  await watchSignals(page);
  await page.route('**/api/accounts/options', (route) =>
    route.fulfill({ json: passkeyOptions(base64Url(randomBytes(16))) }),
  );
  await answerInTurn(page, '/api/accounts', 'POST', [
    { status: 409, json: apiError('name_taken') },
  ]);

  await page.goto('/');
  await page.getByTestId('account-create-button').click();
  await fillNewCatalog(page, NAME);

  await expect(page.getByTestId('account-new-catalog-form')).toContainText(
    'Another catalog has this name.',
  );
  const [made] = await softwarePasskeyIds(page);
  await expect
    .poll(() => page.evaluate(() => (window as unknown as { signals: unknown[] }).signals))
    .toEqual([{ rpId: 'localhost', credentialId: made }]);
});

test("asks for the server's sign-up password, and says when it's wrong", async ({ page }) => {
  const secret = makeSignInSecret();
  const options = await answerInTurn(page, '/api/accounts/options', 'POST', [
    { status: 403, json: apiError('invalid_signup_password') },
    { status: 403, json: apiError('invalid_signup_password') },
    { status: 200, json: passkeyOptions(base64Url(randomBytes(16))) },
  ]);
  const creations = await answerInTurn(page, '/api/accounts', 'POST', [signedIn(secret)]);
  await mockAccount(page, secret);
  const signupPassword = page.getByTestId('account-signup-password-input');

  await page.goto('/');
  await page.getByTestId('account-create-button').click();
  await fillNewCatalog(page, NAME);
  await expect(signupPassword).toBeFocused();
  await signupPassword.fill('wrong one');
  await page.getByTestId('account-new-catalog-button').click();
  await expect(page.getByTestId('account-new-catalog-form')).toContainText(
    "This isn't the server's sign-up password.",
  );
  await signupPassword.fill(' the right one ');
  await page.getByTestId('account-new-catalog-button').click();

  await expect(page.getByTestId('assistant-input')).toBeVisible();
  expect(options.map(({ body }) => (body as AccountOptionsRequest).signupPassword)).toEqual([
    undefined,
    'wrong one',
    'the right one',
  ]);
  // The creation takes the passkey alone: the options held the sign-up password.
  expect(Object.keys(creations[0].body as object).sort()).toEqual(['label', 'registration']);
});

test('says when the server holds its catalog and creates no more', async ({ page }) => {
  await answerInTurn(page, '/api/accounts/options', 'POST', [
    { status: 403, json: apiError('signup_closed') },
  ]);

  await page.goto('/');
  await page.getByTestId('account-create-button').click();
  await fillNewCatalog(page, NAME);

  await expect(page.getByTestId('account-new-catalog-error')).toHaveText(
    'This Loot Explorer server already holds its catalog and creates no more. Sign in to it instead.',
  );
  await page.getByTestId('account-new-catalog-back-button').click();
  await expect(page.getByTestId('account-sign-in-form')).toBeVisible();
});

test('signs in with a one-time code, which makes a passkey of the device', async ({ page }) => {
  const secret = makeSignInSecret();
  const userId = base64Url(randomBytes(16));
  const options = await answerInTurn(page, '/api/sign-ins/code/options', 'POST', [
    { status: 401, json: apiError('unauthorized') },
    { status: 200, json: passkeyOptions(userId) },
  ]);
  const signIns = await answerInTurn(page, '/api/sign-ins/code', 'POST', [signedIn(secret)]);
  await mockAccount(page, secret);
  const error = page.getByTestId('account-code-error');

  await page.goto('/');
  await page.getByTestId('account-use-code-button').click();
  await page.getByTestId('account-code-name-input').fill(NAME);
  await page.getByTestId('account-code-input').fill('7KQ2-M9XD-4TWB-PH3S');
  await page.getByTestId('account-code-button').click();
  await expect(error).toContainText("The name or the code isn't right, or the code has expired.");
  await page.getByTestId('account-code-input').fill(' 7KQ2-M9XD-4TWB-PH3R ');
  await page.getByTestId('account-code-button').click();

  await expect(page.getByTestId('assistant-input')).toBeVisible();
  expect(options.map(({ body }) => body)).toEqual([
    { name: NAME, code: '7KQ2-M9XD-4TWB-PH3S' },
    { name: NAME, code: '7KQ2-M9XD-4TWB-PH3R' },
  ]);
  const [made] = await softwarePasskeyIds(page);
  expect(signIns[0].body as CodeSignInRequest).toMatchObject({
    label: deviceName(),
    registration: { rawId: made },
  });
});

test('offers no way in on plain HTTP, and says where the app opens', async ({ page }) => {
  await page.addInitScript(() =>
    Object.defineProperty(window, 'isSecureContext', { value: false, configurable: true }),
  );

  await page.goto('/');

  await expect(page.getByTestId('account-insecure-notice')).toContainText(
    'Open this server at its HTTPS address, or at localhost on the computer that runs it.',
  );
  await expect(page.getByTestId('account-sign-in-form')).toHaveCount(0);
  await expect(page.getByRole('button')).toHaveCount(0);
});

test('adds a passkey in two steps, confirmed by a passkey of the catalog', async ({ page }) => {
  const secret = makeSignInSecret();
  await storeSignIn(page, secret);
  const passkeys = [passkey('passkey-1', 'This Mac')];
  await mockAccount(page, secret, passkeys);
  await page.route('**/api/confirmations/options', (route) =>
    route.fulfill({ json: assertionOptions() }),
  );
  await page.route('**/api/passkeys/options', (route) =>
    route.fulfill({ json: passkeyOptions(base64Url(randomBytes(16))) }),
  );
  const added = passkey('passkey-2', 'Work laptop', false);
  // Registered after mockAccount, so Playwright tries it first, and it passes the reads on.
  const registrations = await answerInTurn(
    page,
    '/api/passkeys',
    'POST',
    [
      { status: 403, json: apiError('unconfirmed') },
      { status: 201, json: added },
    ],
    (count) => {
      if (count === 2) passkeys.push(added);
    },
  );
  const dialog = page.getByTestId('passkey-confirmation-dialog');
  const confirm = page.getByTestId('passkey-confirmation-confirm-button');

  await page.goto('/settings');
  await holdPasskey(page);
  const [held] = await softwarePasskeyIds(page);
  await page.getByTestId('settings-passkey-name-input').fill(' Work laptop ');
  await page.getByTestId('settings-passkey-add-button').click();
  await expect(confirm).toHaveText('Confirm');
  await confirm.click();
  await expect(page.getByTestId('passkey-confirmation-message')).toContainText(
    'Confirmed. Now make the passkey "Work laptop"',
  );
  await confirm.click();
  // The refused confirmation is spent, so the dialog asks for another.
  await expect(dialog).toContainText("This passkey isn't one of this catalog's.");
  await expect(confirm).toHaveText('Confirm');
  await confirm.click();
  await confirm.click();

  await expect(dialog).toHaveCount(0);
  await expect(page.getByTestId('settings-passkey-label')).toHaveText(['This Mac', 'Work laptop']);
  await expect(page.getByTestId('settings-passkey-sync')).toHaveText([
    'Syncs',
    'Stays on one device',
  ]);
  const [first, second] = registrations.map(({ body }) => body as RegisterPasskeyRequest);
  expect(second.label).toBe('Work laptop');
  // Each try confirmed with a passkey that the device held, the newest, and made one of its own.
  expect(first.confirmation).toMatchObject({
    rawId: held,
    response: { signature: expect.any(String) },
  });
  expect(second.confirmation).toMatchObject({ rawId: first.registration.rawId });
  expect(await softwarePasskeyIds(page)).toEqual([
    held,
    first.registration.rawId,
    second.registration.rawId,
  ]);
});

test('removes a passkey but the last, confirmed by a passkey', async ({ page }) => {
  const secret = makeSignInSecret();
  await storeSignIn(page, secret);
  const passkeys = [passkey('passkey-1', 'This Mac'), passkey('passkey-2', 'Old phone')];
  await mockAccount(page, secret, passkeys);
  await page.route('**/api/confirmations/options', (route) =>
    route.fulfill({ json: assertionOptions() }),
  );
  const removals = await answerInTurn(
    page,
    '/api/passkeys/passkey-2',
    'DELETE',
    [{ status: 409, json: apiError('last_passkey') }, { status: 204 }],
    (count) => {
      if (count === 2) passkeys.pop();
    },
  );
  const dialog = page.getByTestId('passkey-confirmation-dialog');

  await page.goto('/settings');
  await holdPasskey(page);
  await page.getByRole('button', { name: 'Remove Old phone' }).click();
  await page.getByTestId('passkey-confirmation-confirm-button').click();
  await expect(dialog).toContainText("The catalog's last passkey stays");
  await page.getByTestId('passkey-confirmation-confirm-button').click();

  await expect(dialog).toHaveCount(0);
  await expect(page.getByTestId('settings-passkey-label')).toHaveText(['This Mac']);
  // The last one has no Remove.
  await expect(page.getByTestId('settings-passkey-remove-button')).toHaveCount(0);
  expect(removals.map(({ body }) => Object.keys(body as object))).toEqual([
    ['confirmation'],
    ['confirmation'],
  ]);
});

test('marks a passkey that stays on one device, and asks for a second one', async ({ page }) => {
  const secret = makeSignInSecret();
  await storeSignIn(page, secret);
  await mockAccount(page, secret, [passkey('passkey-1', 'Security key', false)]);

  await page.goto('/settings');

  await expect(page.getByTestId('settings-passkey-sync')).toHaveText(['Stays on one device']);
  await expect(page.getByTestId('settings-passkeys-second-notice')).toContainText(
    'Your only passkey stays on one device.',
  );
});

test('gives a code for a new device, confirmed by a passkey', async ({ page }) => {
  const secret = makeSignInSecret();
  await storeSignIn(page, secret);
  await mockAccount(page, secret);
  await page.route('**/api/confirmations/options', (route) =>
    route.fulfill({ json: assertionOptions() }),
  );
  const code: OneTimeCodeResponse = {
    code: '7KQ2-M9XD-4TWB-PH3R',
    name: NAME,
    expiresAt: Date.now() + 10 * 60 * 1000,
  };
  const codes = await answerInTurn(page, '/api/one-time-codes', 'POST', [
    { status: 201, json: code },
  ]);
  const shown = page.getByTestId('settings-device-code-dialog');

  await page.goto('/settings');
  await holdPasskey(page);
  await page.getByTestId('settings-add-device-button').click();
  await page.getByTestId('passkey-confirmation-confirm-button').click();

  await expect(page.getByTestId('settings-device-code')).toHaveText(code.code);
  await expect(page.getByTestId('settings-device-code-name')).toHaveText(NAME);
  await expect(shown).toContainText('Type it on your own device alone');
  expect(Object.keys(codes[0].body as object)).toEqual(['confirmation']);
  await page.getByTestId('settings-device-code-done-button').click();
  await expect(shown).toHaveCount(0);
  // Nothing on the device keeps the code.
  expect(await storedState(page)).not.toContain(code.code);
});

test('deletes the catalog, confirmed by a passkey, after a refusal and a failure', async ({
  page,
}) => {
  const secret = makeSignInSecret();
  await storeSignIn(page, secret);
  await mockAccount(page, secret);
  await page.route('**/api/confirmations/options', (route) =>
    route.fulfill({ json: assertionOptions() }),
  );
  // Registered after mockAccount, so Playwright tries it first, and it passes the reads on. The
  // second deletion fails as one does while the database is down, and changes nothing.
  const deletions = await answerInTurn(page, '/api/accounts/me', 'DELETE', [
    { status: 403, json: apiError('unconfirmed') },
    { status: 500 },
    { status: 204 },
  ]);
  const dialog = page.getByTestId('passkey-confirmation-dialog');
  const confirm = page.getByTestId('passkey-confirmation-confirm-button');

  await page.goto('/settings');
  await holdPasskey(page);
  await page.getByTestId('settings-delete-account-button').click();
  await expect(page.getByTestId('passkey-confirmation-message')).toContainText('3 things');
  await confirm.click();
  await expect(dialog).toContainText("This passkey isn't one of this catalog's.");
  await confirm.click();
  await expect(dialog).toContainText('The catalog could not be deleted. Please try again.');
  expect(await storedSignIn(page)).not.toBeNull();
  await confirm.click();

  await expect(page.getByTestId('account-sign-in-form')).toBeVisible();
  expect(deletions.map(({ body }) => Object.keys(body as object))).toEqual([
    ['confirmation'],
    ['confirmation'],
    ['confirmation'],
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
