import { expect, type Page, test } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import { makeSignInSecret, storeSignIn } from './utils/account-utils';
import { mockEmptyConversation } from './utils/assistant-utils';
import { mockVersion } from './utils/version-utils';

type AccountResponse = components['schemas']['AccountResponse'];
type AssistantAnswerEvent = components['schemas']['AssistantAnswerEvent'];
type ItemListResponse = components['schemas']['ItemListResponse'];
type PasskeyList = components['schemas']['PasskeyList'];
type Profile = components['schemas']['Profile'];
type UsageResponse = components['schemas']['UsageResponse'];

const SECRET = makeSignInSecret();
const UNREACHABLE_MESSAGE =
  "Can't reach the Loot Explorer server. Check your connection and try again.";

type Network = {
  /** Take the network away, or give it back. */
  setOnline: (isOnline: boolean) => Promise<void>;
  /** The requests that went out without a network, each as its method and path, in their order. */
  failed: string[];
};

/**
 * A network that a test takes away: the browser counts itself offline, and every request to the
 * API fails as it does on a device without a network. A route fails them, because Chromium's
 * routes answer a request before its offline mode would. Registered after the test's other
 * routes, so that Playwright tries it first. WebKit's offline mode fails a request before its
 * routes see it, so the failures are counted as the page reports them.
 */
const mockNetwork = async (page: Page): Promise<Network> => {
  let isDown = false;
  const failed: string[] = [];
  await page.route('**/api/**', (route) =>
    isDown ? route.abort('internetdisconnected') : route.fallback(),
  );
  page.on('requestfailed', (request) => {
    const { pathname } = new URL(request.url());
    if (isDown && pathname.startsWith('/api/')) failed.push(`${request.method()} ${pathname}`);
  });
  const setOnline = async (isOnline: boolean): Promise<void> => {
    isDown = !isOnline;
    await page.context().setOffline(!isOnline);
  };
  return { setOnline, failed };
};

test.beforeEach(async ({ page }) => {
  await storeSignIn(page, SECRET);
  const catalog: ItemListResponse = { items: [] };
  await page.route('**/api/items', (route) => route.fulfill({ json: catalog }));
  await mockEmptyConversation(page);
});

// The app sends every request whatever the browser says of its network, so a request without one
// fails as an unreachable server does, where the query client's default would hold it, with no
// error and no end, until the browser counts itself online again.
test('fails a message sent without a network, and sends it again once the network is back', async ({
  page,
}) => {
  const event: AssistantAnswerEvent = {
    type: 'answer',
    answer: {
      reply: 'Two items.',
      question: null,
      items: [],
      sources: [],
      toolCalls: [],
      usage: null,
      needsLocation: false,
      replaceable: null,
      purchase: null,
      openItemId: null,
    },
  };
  await page.route('**/api/assistant/messages', (route) =>
    route.request().method() === 'POST'
      ? route.fulfill({
          contentType: 'text/event-stream',
          body: `data: ${JSON.stringify(event)}\n\n`,
        })
      : route.fallback(),
  );
  const network = await mockNetwork(page);
  await page.goto('/');
  await expect(page.getByTestId('assistant-input')).toBeVisible();
  await network.setOnline(false);

  await page.getByTestId('assistant-input').fill('What do I own?');
  await page.getByTestId('assistant-send').click();

  const error = page.getByTestId('assistant-error');
  await expect(error).toContainText(UNREACHABLE_MESSAGE);
  await expect.poll(() => network.failed).toEqual(['POST /api/assistant/messages']);

  await network.setOnline(true);
  await page.getByTestId('assistant-error-retry-button').click();

  await expect(page.getByTestId('assistant-message-assistant')).toContainText('Two items.');
  await expect(error).toHaveCount(0);
});

test('says that the server cannot be reached on a page opened without a network, and reads it once the network is back', async ({
  page,
}) => {
  test.slow();
  const account: AccountResponse = {
    createdAt: Date.UTC(2026, 8, 24, 12),
    itemCount: 0,
    name: 'Sam',
    signedInBy: 'password',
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
  const profile: Profile = { notes: [] };
  const passkeys: PasskeyList = { passkeys: [] };
  await page.route('**/api/accounts/me', (route) => route.fulfill({ json: account }));
  await page.route('**/api/usage', (route) => route.fulfill({ json: usage }));
  await page.route('**/api/profile', (route) => route.fulfill({ json: profile }));
  await page.route('**/api/passkeys', (route) => route.fulfill({ json: passkeys }));
  await mockVersion(page);
  const network = await mockNetwork(page);
  await page.goto('/');
  await expect(page.getByTestId('assistant-input')).toBeVisible();
  await network.setOnline(false);

  // Through the menu, because the browser could not load the page itself without a network.
  await page.getByTestId('app-menu-button').click();
  await page.getByTestId('settings-link').click();

  const error = page.getByTestId('settings-profile-error');
  await expect(error).toContainText(UNREACHABLE_MESSAGE, { timeout: 15_000 });
  // The first try and the query client's three retries, which run without a network too.
  await expect
    .poll(() => network.failed.filter((request) => request === 'GET /api/profile'))
    .toHaveLength(4);

  await network.setOnline(true);

  // Nobody pressed *Try again*: a read that failed runs again as the network comes back.
  await expect(page.getByTestId('settings-profile-save-button')).toBeVisible();
  await expect(error).toHaveCount(0);
  await expect(page.getByTestId('settings-account-name')).toHaveText('Sam');
});
