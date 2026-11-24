import { expect, type Page, test } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import { makeSignInSecret, storeSignIn } from './utils/account-utils';
import { makeApiItem } from './utils/item-utils';

type AssistantRequest = components['schemas']['AssistantRequest'];
type AssistantResponse = components['schemas']['AssistantResponse'];
type AssistantEvent =
  | components['schemas']['AssistantStepEvent']
  | components['schemas']['AssistantAnswerEvent']
  | components['schemas']['AssistantErrorEvent'];
type Exchange = components['schemas']['AssistantMessage'];
type ItemListResponse = components['schemas']['ItemListResponse'];
type ToolCall = components['schemas']['ToolCall'];

/** A run that the test holds open: the request's body, and its stream's events, sent one by one. */
type Run = { body: AssistantRequest; send: (event: AssistantEvent) => void; close: () => void };
/** The assistant's endpoint in the page: the exchanges answered so far, and every run, in order. */
type AssistantWindow = Window & { __assistant: { stored: Exchange[]; runs: Run[] } };

const SECRET = makeSignInSecret();
const BOOTS = makeApiItem('Brown Chelsea boots', { category: 'footwear', colors: ['brown'] });

const answer = (reply: string, fields: Partial<AssistantResponse> = {}): AssistantResponse => ({
  reply,
  question: null,
  items: [],
  sources: [],
  toolCalls: [],
  usage: null,
  needsLocation: false,
  replaceable: null,
  purchase: null,
  openItemId: null,
  ...fields,
});

const SEARCH: ToolCall = {
  name: 'search_catalog',
  arguments: { query: 'boots' },
  status: 'ok',
  durationMs: 40,
  summary: '1 item',
};
const FAILED_LIST: ToolCall = {
  name: 'list_catalog',
  arguments: { categories: ['footwear'] },
  status: 'error',
  durationMs: 12,
  summary: 'failed',
};
const UNKNOWN: ToolCall = {
  name: 'a_tool_of_a_later_version',
  arguments: {},
  status: 'ok',
  durationMs: 5,
  summary: 'done',
};
const RENAME: ToolCall = {
  name: 'update_item',
  arguments: { item: '1C', name: 'Brown boots' },
  status: 'ok',
  durationMs: 30,
  summary: 'Brown Chelsea boots: name',
};

/**
 * Put the assistant's endpoint in the page, in place of `fetch` for its path, because a route of
 * Playwright answers with the whole body at once: each message's run stays open, and the test
 * sends its events one by one with `sendStep()`, `sendAnswer()` and `sendError()`. A read gets the
 * exchanges answered so far, oldest first. Every other request goes on to the routes.
 */
const installAssistant = async (page: Page): Promise<void> => {
  await page.addInitScript(() => {
    const realFetch = window.fetch.bind(window);
    const encoder = new TextEncoder();
    const assistant: AssistantWindow['__assistant'] = { stored: [], runs: [] };
    (window as AssistantWindow).__assistant = assistant;
    window.fetch = async (input, init) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
      if (!url.endsWith('/api/assistant/messages')) return realFetch(input, init);
      if ((init?.method ?? 'GET') === 'GET') {
        return Response.json({ messages: assistant.stored });
      }
      let controller: ReadableStreamDefaultController<Uint8Array> | undefined;
      const stream = new ReadableStream<Uint8Array>({
        start: (opened) => {
          controller = opened;
        },
      });
      assistant.runs.push({
        body: JSON.parse(String(init?.body)),
        send: (event) => controller?.enqueue(encoder.encode(`data: ${JSON.stringify(event)}\n\n`)),
        close: () => controller?.close(),
      });
      return new Response(stream, { headers: { 'Content-Type': 'text/event-stream' } });
    };
  });
};

const runIds = (page: Page): Promise<string[]> =>
  page.evaluate(() => (window as AssistantWindow).__assistant.runs.map((run) => run.body.id));

/** Send a step event on the latest run. */
const sendStep = (page: Page, toolCall: ToolCall) =>
  page.evaluate((call) => {
    (window as AssistantWindow).__assistant.runs.at(-1)?.send({ type: 'step', toolCall: call });
  }, toolCall);

/** End the latest run with its answer, which the server stores with the message. */
const sendAnswer = (page: Page, result: AssistantResponse) =>
  page.evaluate((answered) => {
    const assistant = (window as AssistantWindow).__assistant;
    const run = assistant.runs.at(-1);
    if (run === undefined) throw new Error('No message was sent');
    assistant.stored.push({ id: run.body.id, text: run.body.text, answer: answered });
    run.send({ type: 'answer', answer: answered });
    run.close();
  }, result);

/** End the latest run with an error. */
const sendError = (page: Page) =>
  page.evaluate(() => {
    const run = (window as AssistantWindow).__assistant.runs.at(-1);
    run?.send({
      type: 'error',
      error: { code: 'provider_error', message: 'Developer text that the UI never shows.' },
      usage: null,
    });
    run?.close();
  });

const ask = async (page: Page, text: string): Promise<void> => {
  await page.getByTestId('assistant-input').fill(text);
  await page.getByTestId('assistant-send').click();
  await expect.poll(async () => (await runIds(page)).length).toBeGreaterThan(0);
};

const goToCatalog = async (page: Page): Promise<void> => {
  await page.getByTestId('app-menu-button').click();
  await page.getByTestId('catalog-link').click();
  await expect(page).toHaveURL('/things');
  await expect(page.getByTestId('catalog-tile')).toHaveCount(1);
};

test.beforeEach(async ({ page }) => {
  await storeSignIn(page, SECRET);
  const catalog: ItemListResponse = { items: [BOOTS] };
  await page.route('**/api/items', (route) => route.fulfill({ json: catalog }));
  await page.route(`**/api/items/${BOOTS.id}`, (route) => route.fulfill({ json: BOOTS }));
  await installAssistant(page);
});

test('shows each step of the run in words, and the answer keeps the calls as they were made', async ({
  page,
}) => {
  await page.goto('/');
  await ask(page, 'Where are my boots?');

  await sendStep(page, SEARCH);
  await sendStep(page, FAILED_LIST);
  await sendStep(page, UNKNOWN);

  await expect(page.getByTestId('assistant-steps').getByRole('listitem')).toHaveText([
    'Searched your things for “boots”: 1 item',
    'Could not list your things',
    'Did a step',
  ]);
  await expect(page.getByTestId('assistant-progress')).toBeVisible();

  await sendAnswer(page, answer('In the hall.', { toolCalls: [SEARCH, FAILED_LIST, UNKNOWN] }));

  await expect(page.getByTestId('assistant-message-assistant')).toContainText('In the hall.');
  await expect(page.getByTestId('assistant-steps')).toHaveCount(0);
  const calls = page.getByTestId('assistant-tool-calls');
  await calls.locator('summary').click();
  await expect(calls).toContainText('search_catalog({"query":"boots"}) → ok, 1 item, 40 ms');
});

test('adds the answer to the chat while the person is on another page, and leaves them there', async ({
  page,
}) => {
  await page.goto('/');
  await ask(page, 'Rename my boots and show them');
  await sendStep(page, SEARCH);
  await expect(page.getByTestId('assistant-steps')).toBeVisible();

  await goToCatalog(page);
  // The answer's change reads the catalog again, which tells that the answer has arrived.
  const catalogRead = page.waitForRequest(
    (request) => request.method() === 'GET' && request.url().endsWith('/api/items'),
  );
  await sendAnswer(
    page,
    answer('Renamed them.', {
      items: [{ id: BOOTS.id, name: BOOTS.name }],
      toolCalls: [SEARCH, RENAME],
      openItemId: BOOTS.id,
    }),
  );
  await catalogRead;

  // The answer names an item to open, which only the chat that sent the message opens.
  await expect(page).toHaveURL('/things');
  await expect(page.getByTestId('item-dialog')).toHaveCount(0);

  await page.getByTestId('catalog-back-home-link').click();

  await expect(page).toHaveURL('/');
  await expect(page.getByTestId('assistant-message-user')).toHaveText([
    'Rename my boots and show them',
  ]);
  await expect(page.getByTestId('assistant-message-assistant')).toContainText('Renamed them.');
  await expect(page.getByTestId('assistant-progress')).toHaveCount(0);
  await page.getByTestId('assistant-input').fill('Thanks');
  await expect(page.getByTestId('assistant-send')).toBeEnabled();
});

test('shows the message on its way, its steps and its progress in a chat opened again during the run', async ({
  page,
}) => {
  await page.goto('/');
  await ask(page, 'Show me my boots');
  await sendStep(page, SEARCH);

  await goToCatalog(page);
  await page.getByTestId('catalog-back-home-link').click();

  await expect(page.getByTestId('assistant-message-user')).toHaveText(['Show me my boots']);
  const steps = page.getByTestId('assistant-steps').getByRole('listitem');
  await expect(steps).toHaveText(['Searched your things for “boots”: 1 item']);
  await expect(page.getByTestId('assistant-progress')).toBeVisible();
  // The message is still on its way, so the next one waits.
  await page.getByTestId('assistant-input').fill('And my coat?');
  await expect(page.getByTestId('assistant-send')).toBeDisabled();

  await sendStep(page, FAILED_LIST);
  await expect(steps).toHaveCount(2);

  await sendAnswer(
    page,
    answer('Here they are.', {
      items: [{ id: BOOTS.id, name: BOOTS.name }],
      toolCalls: [SEARCH, FAILED_LIST],
      openItemId: BOOTS.id,
    }),
  );

  // This chat did not send the message, so its answer opens nothing.
  await expect(page.getByTestId('assistant-message-assistant')).toContainText('Here they are.');
  await expect(page.getByTestId('assistant-progress')).toHaveCount(0);
  await expect(page).toHaveURL('/');
  await expect(page.getByTestId('assistant-send')).toBeEnabled();
  expect(await runIds(page)).toHaveLength(1);
});

test('shows the retry of a run that failed while the person was on another page', async ({
  page,
}) => {
  await page.goto('/');
  await ask(page, 'Show me my boots');

  await goToCatalog(page);
  await sendError(page);
  await page.getByTestId('catalog-back-home-link').click();

  await expect(page.getByTestId('assistant-message-user')).toHaveText(['Show me my boots']);
  await expect(page.getByTestId('assistant-error')).toBeVisible();

  await page.getByTestId('assistant-error-retry-button').click();

  await expect.poll(async () => (await runIds(page)).length).toBe(2);
  const [first, again] = await runIds(page);
  expect(again).toBe(first);
  await sendAnswer(page, answer('Here they are.'));
  await expect(page.getByTestId('assistant-message-assistant')).toContainText('Here they are.');
  await expect(page.getByTestId('assistant-error')).toHaveCount(0);
});

test('holds the conversation in a log, and keeps the focus in the message field', async ({
  page,
}) => {
  await page.goto('/');
  const log = page.getByRole('log', { name: 'Conversation' });
  await expect(log.getByTestId('assistant-intro')).toBeVisible();

  await ask(page, 'Where are my boots?');
  await sendAnswer(page, answer('In the hall.'));

  await expect(log.getByTestId('assistant-message-user')).toHaveText(['Where are my boots?']);
  await expect(log.getByTestId('assistant-message-assistant')).toContainText('In the hall.');
  await expect(page.getByTestId('assistant-input')).toBeFocused();
});
