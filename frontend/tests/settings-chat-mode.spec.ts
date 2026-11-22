import { expect, type Page, test } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import { makeSignInSecret, storeSignIn } from './utils/account-utils';
import { mockVersion } from './utils/version-utils';

type AccountResponse = components['schemas']['AccountResponse'];
type ChatModeRequest = components['schemas']['ChatModeRequest'];
type UsageResponse = components['schemas']['UsageResponse'];

const SECRET = makeSignInSecret();
const QUICK_TEXT = 'Answers come sooner and cost less.';
const THOROUGH_TEXT = 'Answers are fuller, but take longer and cost more.';

type Sent = { method: string; authorization: string | undefined; body: ChatModeRequest };

/** The account's mode as the server holds it, and the saves sent to it. */
type Server = {
  chatMode: AccountResponse['chatMode'];
  /** Whether the next saves fail with a 500 */
  failing: boolean;
  /** A save waits for it before its answer, while it is set */
  held: Promise<void> | null;
  sent: Sent[];
};

/**
 * Answer the reads of Settings, with the account's mode as `server` holds it at each read, and the
 * saves of the mode, which change it there unless they fail.
 */
const mockServer = async (
  page: Page,
  chatMode: AccountResponse['chatMode'] = 'quick',
): Promise<Server> => {
  const server: Server = { chatMode, failing: false, held: null, sent: [] };
  const usage: UsageResponse = {
    requestCount: 0,
    totalTokens: 0,
    totalCents: 0,
    firstRequestAt: null,
    lastRequestAt: null,
    transcription: { requestCount: 0, totalTokens: 0, totalCents: 0 },
    privacy: { requestCount: 0, totalTokens: 0, totalCents: 0 },
  };
  await page.route('**/api/accounts/me', (route) => {
    const account: AccountResponse = {
      createdAt: Date.UTC(2026, 8, 24, 12),
      itemCount: 3,
      name: 'Sam',
      signedInBy: 'password',
      chatMode: server.chatMode,
    };
    return route.fulfill({ json: account });
  });
  await page.route('**/api/accounts/me/chat-mode', async (route) => {
    const request = route.request();
    const body = request.postDataJSON() as ChatModeRequest;
    server.sent.push({
      method: request.method(),
      authorization: request.headers().authorization,
      body,
    });
    await server.held;
    if (server.failing) return route.fulfill({ status: 500 });
    server.chatMode = body.chatMode;
    return route.fulfill({ status: 204 });
  });
  await page.route('**/api/usage', (route) => route.fulfill({ json: usage }));
  await page.route('**/api/profile', (route) => route.fulfill({ json: { notes: [] } }));
  await page.route('**/api/passkeys', (route) => route.fulfill({ json: { passkeys: [] } }));
  await mockVersion(page);
  return server;
};

/** Expect `mode` pressed, the other not, and the line of `mode` under them. */
const expectMode = async (page: Page, mode: ChatModeRequest['chatMode']): Promise<void> => {
  await expect(page.getByTestId('settings-chat-mode-quick')).toHaveAttribute(
    'aria-pressed',
    String(mode === 'quick'),
  );
  await expect(page.getByTestId('settings-chat-mode-thorough')).toHaveAttribute(
    'aria-pressed',
    String(mode === 'thorough'),
  );
  await expect(page.getByTestId('settings-chat-description')).toContainText(
    mode === 'quick' ? QUICK_TEXT : THOROUGH_TEXT,
  );
};

test.beforeEach(async ({ page }) => {
  await storeSignIn(page, SECRET);
});

test('starts quick, shows the mode chosen at once, and keeps it on a reload', async ({ page }) => {
  const server = await mockServer(page);

  await page.goto('/settings');

  const answers = page.getByRole('group', { name: 'Answers' });
  await expect(answers).toBeVisible();
  await expectMode(page, 'quick');
  await expect(page.getByTestId('settings-chat-description')).toContainText(
    'For the chat and Before you buy, on all your devices.',
  );

  // The mode already chosen sends nothing.
  await page.getByTestId('settings-chat-mode-quick').click();

  const answer = Promise.withResolvers<void>();
  server.held = answer.promise;
  const saved = page.waitForResponse('**/api/accounts/me/chat-mode');
  await page.getByTestId('settings-chat-mode-thorough').click();

  // Shown before the server answers
  await expectMode(page, 'thorough');
  answer.resolve();
  await saved;
  expect(server.sent).toEqual([
    { method: 'PUT', authorization: `Bearer ${SECRET}`, body: { chatMode: 'thorough' } },
  ]);
  await expect(page.getByTestId('settings-chat-error')).toHaveCount(0);

  await page.reload();

  await expectMode(page, 'thorough');
});

test('puts the old mode back with a line when the save fails, and saves on the next try', async ({
  page,
}) => {
  const server = await mockServer(page);
  server.failing = true;
  await page.goto('/settings');
  await expectMode(page, 'quick');

  await page.getByTestId('settings-chat-mode-thorough').click();

  await expect(page.getByTestId('settings-chat-error')).toHaveText(
    "Couldn't change how answers are made. Try again.",
  );
  await expectMode(page, 'quick');

  server.failing = false;
  await page.getByTestId('settings-chat-mode-thorough').click();

  await expectMode(page, 'thorough');
  await expect(page.getByTestId('settings-chat-error')).toHaveCount(0);
  expect(server.sent.map(({ body }) => body.chatMode)).toEqual(['thorough', 'thorough']);
  expect(server.chatMode).toBe('thorough');
});

test('offers no choice on a server of one model', async ({ page }) => {
  await mockServer(page, null);

  await page.goto('/settings');

  // The rest of AI use shows all the same.
  await expect(page.getByTestId('settings-ai-date-range')).toHaveText('No AI requests yet.');
  await expect(page.getByTestId('settings-show-ai-costs-checkbox')).toBeVisible();
  await expect(page.getByRole('group', { name: 'Answers' })).toHaveCount(0);
  await expect(page.getByTestId('settings-chat-mode-quick')).toHaveCount(0);
});
