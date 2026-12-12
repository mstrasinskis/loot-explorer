import { randomUUID } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { type ConsoleMessage, expect, type Locator, type Page, test } from '@playwright/test';
import { installSoftwarePasskeys } from '../tests/utils/passkey-utils';

/**
 * The built app on the real backend, which `playwright.built.config.ts` starts, with nothing
 * mocked: what a broken build, policy, sign-in cookie or static serving would fail, and nothing
 * more. The specs in `tests/` cover the screens over a mocked API.
 */

// What every request of the API needs, but those that the browser loads by their URL
const CLIENT_HEADER = { 'X-Requested-With': 'loot-explorer' };
const SIGN_IN_COOKIE = 'loot_sign_in';
const PHOTO = path.join(import.meta.dirname, '../tests/assets/demo-small-stuff-01.jpg');

/**
 * The form asks for the server's sign-up password only once the server has refused the options
 * of a creation without it, and that 403 is logged twice: by the browser, and by the app's
 * client.
 */
const isSignUpRefusal = (message: ConsoleMessage): boolean =>
  message.text().startsWith('/api/accounts/options answered 403 invalid_signup_password') ||
  (message.location().url.endsWith('/api/accounts/options') && message.text().includes('403'));

/**
 * Give the page an authenticator that the real server verifies: Chromium's virtual one, over CDP,
 * and in WebKit, which has none, the software authenticator of the specs.
 */
const addAuthenticator = async (page: Page, browserName: string): Promise<void> => {
  if (browserName !== 'chromium') {
    await installSoftwarePasskeys(page);
    return;
  }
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

/** Whether the `<img>` has loaded its picture. */
const hasLoaded = (image: Locator): Promise<boolean> =>
  image.evaluate((element: HTMLImageElement) => element.complete && element.naturalWidth > 0);

test('runs the built app under its policy, signed in by its cookie alone', async ({
  page,
  context,
  browserName,
}, testInfo) => {
  const problems: string[] = [];
  page.on('console', (message) => {
    if (message.type() === 'error' && !isSignUpRefusal(message)) problems.push(message.text());
  });
  page.on('pageerror', (error) => problems.push(error.message));
  await page.addInitScript(() => {
    document.addEventListener('securitypolicyviolation', (event) => {
      console.error(`securitypolicyviolation: ${event.violatedDirective} ${event.blockedURI}`);
    });
  });
  await addAuthenticator(page, browserName);
  const name = `Smoke ${testInfo.project.name} ${randomUUID().slice(0, 8)}`;
  const signupPassword = process.env.LOOT_BUILT_SIGNUP_PASSWORD ?? '';

  await test.step('creates a catalog with its passkey on the start screen, under the policy', async () => {
    const response = await page.goto('/');
    expect(response?.headers()['content-security-policy']).toContain("script-src 'self'");
    await page.getByTestId('account-create-button').click();
    await page.getByTestId('account-new-name-input').fill(name);
    await page.getByTestId('account-new-catalog-button').click();
    await page.getByTestId('account-signup-password-input').fill(signupPassword);
    await page.getByTestId('account-new-catalog-button').click();
    await expect(page.getByTestId('assistant-intro')).toBeVisible();
  });

  const id = randomUUID();
  await test.step('adds a thing with a photo through the API, signed in by the cookie', async () => {
    const saved = await page.request.put(`/api/items/${id}`, {
      headers: CLIENT_HEADER,
      data: {
        name: 'Electric kettle',
        notes: [],
        colors: ['white'],
        purchaseDate: -1,
        purchasePrice: 0,
        annualUpkeep: 0,
        daysBetweenUses: 0,
        storedIn: '',
        isContainer: false,
        category: 'kitchen',
      },
    });
    expect(saved.status()).toBe(201);
    const photo = await page.request.put(`/api/items/${id}/photo`, {
      headers: CLIENT_HEADER,
      multipart: {
        image: { name: 'kettle.jpg', mimeType: 'image/jpeg', buffer: fs.readFileSync(PHOTO) },
      },
    });
    expect(photo.status()).toBe(200);
  });

  await test.step('shows its pictures on the catalog page and on a reloaded deep link', async () => {
    // Loaded anew, because the app reads the catalog again only after its own writes
    const catalog = await page.goto('/things');
    expect(catalog?.status()).toBe(200);
    const tile = page.getByTestId('catalog-tile');
    await expect(tile).toHaveCount(1);
    await expect.poll(() => hasLoaded(tile.locator('img'))).toBe(true);

    // A read that the reload cut short would fail as an unreachable server, which the app logs.
    const itemRead = page.waitForResponse(
      (response) => new URL(response.url()).pathname === `/api/items/${id}`,
    );
    await tile.click();
    await expect(page).toHaveURL(`/things/${id}`);
    await itemRead;
    const reloaded = await page.reload();
    expect(reloaded?.status()).toBe(200);
    await expect(page.getByTestId('item-detail-name')).toHaveText('Electric kettle');
    await expect.poll(() => hasLoaded(page.getByTestId('item-detail-photo'))).toBe(true);
  });

  await test.step("keeps the sign-in out of the page's reach", async () => {
    // HttpOnly keeps the secret from every script; the path alone would hide it from the pages'
    // document.cookie. Only the attributes go into a failure's message, never the secret.
    const cookie = (await context.cookies()).find(({ name }) => name === SIGN_IN_COOKIE);
    expect({ httpOnly: cookie?.httpOnly, path: cookie?.path }).toEqual({
      httpOnly: true,
      path: '/api',
    });
    const inReach = await page.evaluate(() => ({
      cookie: document.cookie.includes('loot_'),
      storage: Object.keys(localStorage).filter((key) =>
        localStorage.getItem(key)?.includes('loot_'),
      ),
    }));
    expect(inReach).toEqual({ cookie: false, storage: [] });
  });

  await test.step('signs out, after which the API refuses the device', async () => {
    await page.getByTestId('item-dialog-close').click();
    await page.getByTestId('app-menu-button').click();
    await page.getByTestId('settings-link').click();
    await page.getByTestId('settings-sign-out-button').click();
    await expect(page.getByTestId('account-sign-in-form')).toBeVisible();
    const cookies = await context.cookies();
    expect(cookies.map(({ name }) => name)).not.toContain(SIGN_IN_COOKIE);
    const items = await page.request.get('/api/items', { headers: CLIENT_HEADER });
    expect(items.status()).toBe(401);
  });

  await test.step('signs in again with the passkey', async () => {
    await page.getByTestId('account-passkey-button').click();
    await expect(page.getByTestId('settings-account-name')).toHaveText(name);
    const items = await page.request.get('/api/items', { headers: CLIENT_HEADER });
    expect(items.status()).toBe(200);
  });

  expect(problems).toEqual([]);
});
