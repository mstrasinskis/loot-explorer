import { expect, type Page, test } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import { makeSignInSecret, storeSignIn } from './utils/account-utils';
import { mockEmptyConversation } from './utils/assistant-utils';
import { makeApiItem } from './utils/item-utils';

type AssistantRequest = components['schemas']['AssistantRequest'];
type AssistantResponse = components['schemas']['AssistantResponse'];
type AssistantConversation = components['schemas']['AssistantConversation'];
type Exchange = components['schemas']['AssistantMessage'];
type AssistantEvent =
  | components['schemas']['AssistantStepEvent']
  | components['schemas']['AssistantAnswerEvent']
  | components['schemas']['AssistantErrorEvent'];
type ErrorResponse = components['schemas']['ErrorResponse'];
type ItemListResponse = components['schemas']['ItemListResponse'];

const SECRET = makeSignInSecret();
const BOOTS = makeApiItem('Brown Chelsea boots', { category: 'footwear', colors: ['brown'] });
const USAGE = {
  model: 'openai/gpt-5.6-luna',
  promptTokens: 312,
  completionTokens: 60,
  totalTokens: 372,
  costCents: 0.030024,
};
const UNAVAILABLE_MESSAGE = 'The assistant is unavailable right now. Try again later.';
// A message's ID, which the chat makes
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
// The clock stands at noon on this day, so that each request carries it as `today`.
const TODAY = '2026-10-11';
const RIGA = { latitude: 56.9496, longitude: 24.1052 };
const WEATHER_CALL = {
  name: 'get_weather',
  arguments: { days: ['2026-10-12'] },
  status: 'ok',
  durationMs: 240,
  summary: 'your location: 8 to 12 °C, light rain',
};

const answer = (reply: string, fields: Partial<AssistantResponse> = {}): AssistantResponse => ({
  reply,
  question: null,
  items: [],
  sources: [],
  toolCalls: [],
  usage: USAGE,
  needsLocation: false,
  replaceable: null,
  purchase: null,
  openItemId: null,
  ...fields,
});

const failedRun: ErrorResponse = {
  error: { code: 'provider_error', message: 'Developer text that the UI never shows.' },
  usage: null,
};

const notFoundResponse: ErrorResponse = {
  error: { code: 'not_found', message: 'Developer text that the UI never shows.' },
  usage: null,
};

/**
 * The response to a request, the run's server-sent events: a step for each of the answer's tool
 * calls, then the answer, or the error of a run that failed. The mock sends them all at once.
 */
const runEvents = (result: AssistantResponse | ErrorResponse) => {
  const events: AssistantEvent[] =
    'reply' in result
      ? [
          ...result.toolCalls.map((toolCall) => ({ type: 'step' as const, toolCall })),
          { type: 'answer', answer: result },
        ]
      : [{ type: 'error', ...result }];
  return {
    contentType: 'text/event-stream',
    body: events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join(''),
  };
};

/**
 * Answer each message with the run of the next of `results`, keep the requests as they arrive, and
 * keep the conversation as the server does: the exchanges that were answered, which a read gets,
 * oldest first, and a clearing deletes.
 */
const mockAssistant = async (
  page: Page,
  results: (AssistantResponse | ErrorResponse)[],
): Promise<AssistantRequest[]> => {
  const requests: AssistantRequest[] = [];
  const pending = [...results];
  let stored: Exchange[] = [];
  await page.route('**/api/assistant/messages', (route) => {
    const request = route.request();
    if (request.method() === 'GET') {
      const conversation: AssistantConversation = { messages: stored };
      return route.fulfill({ json: conversation });
    }
    if (request.method() === 'DELETE') {
      stored = [];
      return route.fulfill({ status: 204 });
    }
    const body = request.postDataJSON() as AssistantRequest;
    requests.push(body);
    const next = pending.shift();
    if (next === undefined) throw new Error('The test mocked fewer answers than it sent');
    if ('reply' in next) stored = [...stored, { id: body.id, text: body.text, answer: next }];
    return route.fulfill(runEvents(next));
  });
  return requests;
};

const ask = async (page: Page, text: string): Promise<void> => {
  await page.getByTestId('assistant-input').fill(text);
  await page.getByTestId('assistant-send').click();
};

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(new Date(2026, 9, 11, 12, 0));
  await storeSignIn(page, SECRET);
  // The chat reads the catalog for the thumbnails of the cited items.
  const catalog: ItemListResponse = { items: [BOOTS] };
  await page.route('**/api/items', (route) => route.fulfill({ json: catalog }));
  await mockEmptyConversation(page);
});

test('shows the answer with its items, sources and tool calls, and sends each message under an ID of its own', async ({
  page,
}) => {
  const requests = await mockAssistant(page, [
    answer('Your Brown Chelsea boots want a leather conditioner.', {
      items: [{ id: BOOTS.id, name: BOOTS.name }],
      sources: [
        {
          chunkId: '11111111-1111-4111-8111-111111111111',
          documentPath: 'care/leather.md',
          title: 'Leather care',
          sectionPath: 'Boots',
        },
      ],
      toolCalls: [
        {
          name: 'list_catalog',
          arguments: { categories: ['footwear'] },
          status: 'ok',
          durationMs: 12,
          summary: '1 item',
        },
      ],
    }),
    answer('Which boots do you mean?', { question: 'The Chelsea boots, or others?' }),
  ]);
  const sentRequest = page.waitForRequest('**/api/assistant/messages');
  await page.goto('/');

  await ask(page, 'How do I care for my boots?');

  await expect(page.getByTestId('assistant-message-user')).toContainText(
    'How do I care for my boots?',
  );
  const reply = page.getByTestId('assistant-message-assistant');
  await expect(reply).toContainText('Your Brown Chelsea boots want a leather conditioner.');
  const card = page.getByTestId('assistant-item-card');
  await expect(card).toContainText('Brown Chelsea boots');
  await expect(card).toHaveAttribute('href', `/item/${BOOTS.id}`);
  await expect(page.getByTestId('assistant-source')).toContainText('Leather care · Boots');
  const toolCalls = page.getByTestId('assistant-tool-calls');
  await expect(toolCalls).toContainText('1 tool call');
  await toolCalls.locator('summary').click();
  await expect(toolCalls).toContainText(
    'list_catalog({"categories":["footwear"]}) → ok, 1 item, 12 ms',
  );
  const request = await sentRequest;
  expect(await request.headerValue('x-requested-with')).toBe('loot-explorer');
  expect(await request.headerValue('authorization')).toBe(`Bearer ${SECRET}`);

  await ask(page, 'And how often?');

  await expect(page.getByTestId('assistant-message-assistant')).toHaveCount(2);
  await expect(page.getByTestId('assistant-question')).toContainText(
    'The Chelsea boots, or others?',
  );
  // The server puts the conversation before the message
  expect(requests).toEqual([
    { id: expect.stringMatching(UUID), text: 'How do I care for my boots?', today: TODAY },
    { id: expect.stringMatching(UUID), text: 'And how often?', today: TODAY },
  ]);
  expect(requests[1]?.id).not.toBe(requests[0]?.id);
});

test('the intro sends What can you do? as an ordinary message, and goes once the chat has a turn', async ({
  page,
}) => {
  const requests = await mockAssistant(page, [
    answer('I find your things, look after them, dress you for the weather and explain the app.', {
      sources: [
        {
          chunkId: '22222222-2222-4222-8222-222222222222',
          documentPath: 'help/what-the-app-does.md',
          title: 'What Loot Explorer can do',
          sectionPath: 'The assistant',
        },
      ],
      toolCalls: [
        {
          name: 'search_help',
          arguments: { question: 'What can you do?' },
          status: 'ok',
          durationMs: 30,
          summary: '5 chunks',
        },
      ],
    }),
  ]);
  await page.goto('/');

  const intro = page.getByTestId('assistant-intro');
  await expect(intro).toContainText('how this app works');
  await expect(page.getByTestId('assistant-example-question')).toHaveText([
    'How do I add my things?',
    'What do I never use?',
    'What should I wear tomorrow?',
    'How do I wash a wool sweater?',
  ]);
  await page.getByTestId('assistant-what-can-you-do').click();

  await expect(page.getByTestId('assistant-message-user')).toHaveText('What can you do?');
  await expect(page.getByTestId('assistant-message-assistant')).toContainText('explain the app');
  await expect(page.getByTestId('assistant-source')).toContainText(
    'What Loot Explorer can do · The assistant',
  );
  await expect(intro).toHaveCount(0);
  expect(requests).toEqual([
    { id: expect.stringMatching(UUID), text: 'What can you do?', today: TODAY },
  ]);
});

test('shows the stored conversation again after a reload, and sends the next message after it', async ({
  page,
}) => {
  const requests = await mockAssistant(page, [
    answer('Which boots do you mean?', { question: 'The Chelsea boots, or others?' }),
    answer('A leather conditioner, twice a year.'),
  ]);
  await page.goto('/');
  await ask(page, 'How do I care for my boots?');
  await expect(page.getByTestId('assistant-question')).toContainText(
    'The Chelsea boots, or others?',
  );

  await page.reload();

  await expect(page.getByTestId('assistant-message-user')).toHaveText(
    'How do I care for my boots?',
  );
  await expect(page.getByTestId('assistant-message-assistant')).toContainText(
    'Which boots do you mean?',
  );
  await expect(page.getByTestId('assistant-question')).toContainText(
    'The Chelsea boots, or others?',
  );
  expect(requests).toHaveLength(1);

  await ask(page, 'The Chelsea boots');

  await expect(page.getByTestId('assistant-message-assistant')).toHaveCount(2);
  await expect(page.getByTestId('assistant-message-assistant').last()).toContainText(
    'A leather conditioner, twice a year.',
  );
  expect(requests.map((request) => request.text)).toEqual([
    'How do I care for my boots?',
    'The Chelsea boots',
  ]);
});

test('clears the chat from the menu after a confirmation, on the server too', async ({ page }) => {
  await mockAssistant(page, [answer('Two things.')]);
  await page.goto('/');
  await ask(page, 'What do I own?');
  await expect(page.getByTestId('assistant-message-assistant')).toContainText('Two things.');

  await page.getByTestId('app-menu-button').click();
  await page.getByTestId('clear-chat-menu-item').click();

  await expect(page.getByTestId('app-dialog-title')).toHaveText('Clear the chat?');

  await page.getByTestId('app-dialog-cancel-button').click();

  await expect(page.getByTestId('app-dialog')).toHaveCount(0);
  await expect(page.getByTestId('assistant-message-assistant')).toHaveCount(1);

  const cleared = page.waitForRequest(
    (request) => request.method() === 'DELETE' && request.url().endsWith('/api/assistant/messages'),
  );
  await page.getByTestId('app-menu-button').click();
  await page.getByTestId('clear-chat-menu-item').click();
  await page.getByTestId('app-dialog-confirm-button').click();
  await cleared;

  await expect(page.getByTestId('assistant-message-user')).toHaveCount(0);
  await expect(page.getByTestId('assistant-message-assistant')).toHaveCount(0);

  await page.reload();

  await expect(page.getByTestId('assistant-input')).toBeEnabled();
  await expect(page.getByTestId('assistant-message-assistant')).toHaveCount(0);
});

test('shows a progress line and holds the next message while a request runs', async ({ page }) => {
  let release = (): void => {};
  const released = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route('**/api/assistant/messages', async (route) => {
    if (route.request().method() !== 'POST') return route.fallback();
    await released;
    await route.fulfill(runEvents(answer('Two items.')));
  });
  await page.goto('/');
  const input = page.getByTestId('assistant-input');

  await ask(page, 'What do I own?');

  await expect(page.getByTestId('assistant-progress')).toBeVisible();
  // The input keeps the focus that the send button took, and takes the next message, which
  // neither the button nor Enter sends before the answer.
  await expect(input).toBeFocused();
  await input.fill('And what do I never use?');
  await input.press('Enter');
  await expect(page.getByTestId('assistant-send')).toBeDisabled();
  await expect(input).toHaveValue('And what do I never use?');

  release();

  await expect(page.getByTestId('assistant-message-assistant')).toContainText('Two items.');
  await expect(page.getByTestId('assistant-progress')).toHaveCount(0);
  await expect(page.getByTestId('assistant-message-user')).toHaveCount(1);
  await expect(input).toBeFocused();
  await expect(input).toHaveValue('And what do I never use?');
  await expect(page.getByTestId('assistant-send')).toBeEnabled();
});

test('shows a failed request with a retry button that sends the message again under its ID', async ({
  page,
}) => {
  const requests = await mockAssistant(page, [failedRun, answer('Two items.')]);
  await page.goto('/');

  await ask(page, 'What do I own?');

  const error = page.getByTestId('assistant-error');
  await expect(error).toContainText(UNAVAILABLE_MESSAGE);
  await expect(page.getByTestId('assistant-message-assistant')).toHaveCount(0);

  await page.getByTestId('assistant-error-retry-button').click();

  await expect(page.getByTestId('assistant-message-assistant')).toContainText('Two items.');
  await expect(error).toHaveCount(0);
  expect(requests).toEqual([
    { id: expect.stringMatching(UUID), text: 'What do I own?', today: TODAY },
    { id: expect.stringMatching(UUID), text: 'What do I own?', today: TODAY },
  ]);
  // Under the first try's ID, so that an answer the server stored meanwhile comes back
  expect(requests[1]?.id).toBe(requests[0]?.id);
});

test('opens a cited item over the chat, pages through the answer, and keeps the conversation', async ({
  page,
}) => {
  const sneakers = makeApiItem('White sneakers', { category: 'footwear', colors: ['white'] });
  const catalog: ItemListResponse = { items: [BOOTS, sneakers] };
  await page.route('**/api/items', (route) => route.fulfill({ json: catalog }));
  for (const item of [BOOTS, sneakers]) {
    await page.route(`**/api/items/${item.id}`, (route) => route.fulfill({ json: item }));
    await page.route(`**/api/items/${item.id}/photo`, (route) =>
      route.fulfill({ status: 404, json: notFoundResponse }),
    );
  }
  await mockAssistant(page, [
    answer('You have Brown Chelsea boots and White sneakers.', {
      items: [BOOTS, sneakers].map(({ id, name }) => ({ id, name })),
    }),
  ]);
  await page.goto('/');
  await ask(page, 'Show all my footwear');
  const cards = page.getByTestId('assistant-item-card');
  await expect(cards).toHaveCount(2);

  await cards.first().click();

  const dialog = page.getByTestId('item-dialog');
  await expect(dialog.getByTestId('item-detail-name')).toHaveText('Brown Chelsea boots');
  await expect(page).toHaveURL(`/item/${BOOTS.id}`);
  await expect(dialog.getByTestId('item-dialog-position')).toHaveText('1 of 2');
  await expect(dialog.getByTestId('item-dialog-previous')).toBeDisabled();

  await dialog.getByTestId('item-dialog-next').click();

  await expect(dialog.getByTestId('item-detail-name')).toHaveText('White sneakers');
  await expect(page).toHaveURL(`/item/${sneakers.id}`);
  await expect(dialog.getByTestId('item-dialog-position')).toHaveText('2 of 2');
  await expect(dialog.getByTestId('item-dialog-next')).toBeDisabled();

  await dialog.getByTestId('item-dialog-previous').click();

  await expect(dialog.getByTestId('item-detail-name')).toHaveText('Brown Chelsea boots');

  await dialog.getByTestId('item-dialog-close').click();

  await expect(dialog).toHaveCount(0);
  await expect(page).toHaveURL('/');
  await expect(page.getByTestId('assistant-message-user')).toContainText('Show all my footwear');
  await expect(page.getByTestId('assistant-message-assistant')).toContainText(
    'You have Brown Chelsea boots and White sneakers.',
  );
});

test('opens the item that the answer names, and keeps the conversation', async ({ page }) => {
  await page.route(`**/api/items/${BOOTS.id}`, (route) => route.fulfill({ json: BOOTS }));
  await page.route(`**/api/items/${BOOTS.id}/photo`, (route) =>
    route.fulfill({ status: 404, json: notFoundResponse }),
  );
  await mockAssistant(page, [
    answer('Here are your Brown Chelsea boots.', {
      items: [{ id: BOOTS.id, name: BOOTS.name }],
      openItemId: BOOTS.id,
    }),
  ]);
  await page.goto('/');

  await ask(page, 'Open my boots');

  const dialog = page.getByTestId('item-dialog');
  await expect(dialog.getByTestId('item-detail-name')).toHaveText('Brown Chelsea boots');
  await expect(page).toHaveURL(`/item/${BOOTS.id}`);
  await expect(page.getByTestId('assistant-message-assistant')).toContainText(
    'Here are your Brown Chelsea boots.',
  );

  await dialog.getByTestId('item-dialog-close').click();

  await expect(dialog).toHaveCount(0);
  await expect(page).toHaveURL('/');
  await expect(page.getByTestId('assistant-message-user')).toContainText('Open my boots');
});

test('reads the catalog again when the assistant changed an item', async ({ page }) => {
  let catalogReads = 0;
  const catalog: ItemListResponse = { items: [BOOTS] };
  await page.route('**/api/items', (route) => {
    catalogReads += 1;
    return route.fulfill({ json: catalog });
  });
  await mockAssistant(page, [
    answer('The boots cost $95 now, up from $20.', {
      items: [{ id: BOOTS.id, name: BOOTS.name }],
      toolCalls: [
        {
          name: 'update_item',
          arguments: { item: '1C', purchase_price: 95 },
          status: 'ok',
          durationMs: 30,
          summary: 'Brown Chelsea boots: price',
        },
      ],
    }),
    answer('Nothing was changed: the price must be zero or more.', {
      toolCalls: [
        {
          name: 'update_item',
          arguments: { item: '1C', purchase_price: -5 },
          status: 'error',
          durationMs: 4,
          summary: 'failed',
        },
      ],
    }),
  ]);
  await page.goto('/');
  await expect(page.getByTestId('assistant-item-card')).toHaveCount(0);
  expect(catalogReads).toBe(1);

  await ask(page, 'Set the price of my boots to $95');

  await expect(page.getByTestId('assistant-message-assistant')).toContainText('$95 now');
  await expect.poll(() => catalogReads).toBe(2);

  // A change that the tool refused leaves the catalog as it was, and nothing is read again
  await ask(page, 'Make it minus five');

  await expect(page.getByTestId('assistant-message-assistant')).toHaveCount(2);
  await expect(page.getByTestId('assistant-item-card')).toHaveCount(1);
  expect(catalogReads).toBe(2);
});

test('offers to share the location when the answer needs it, and sends it with the next requests', async ({
  page,
}) => {
  await page.context().grantPermissions(['geolocation']);
  await page.context().setGeolocation(RIGA);
  const requests = await mockAssistant(page, [
    answer('I need your location or a place.', { needsLocation: true }),
    answer('Take the trench coat and an umbrella.', { toolCalls: [WEATHER_CALL] }),
    answer('Saturday looks dry: the denim jacket.', {
      toolCalls: [{ ...WEATHER_CALL, arguments: { days: ['2026-10-17'] } }],
    }),
  ]);
  await page.goto('/');

  await ask(page, 'What should I wear tomorrow?');

  await expect(page.getByTestId('assistant-message-assistant')).toContainText(
    'I need your location or a place.',
  );
  await expect(page.getByTestId('assistant-weather-credit')).toHaveCount(0);

  await page.getByTestId('assistant-share-location').click();

  await expect(page.getByTestId('assistant-message-user').last()).toHaveText('Use my location');
  await expect(page.getByTestId('assistant-message-assistant').last()).toContainText(
    'Take the trench coat and an umbrella.',
  );
  const credit = page.getByTestId('assistant-weather-credit');
  await expect(credit).toContainText('Weather: Open-Meteo');
  await expect(credit.getByRole('link')).toHaveAttribute('href', 'https://open-meteo.com/');
  await expect(page.getByTestId('assistant-share-location')).toHaveCount(0);

  await ask(page, 'And on Saturday?');

  await expect(page.getByTestId('assistant-message-assistant')).toHaveCount(3);
  // Rounded to two decimals in the browser, and only in the body
  const location = { latitude: 56.95, longitude: 24.11 };
  expect(requests).toEqual([
    { id: expect.stringMatching(UUID), text: 'What should I wear tomorrow?', today: TODAY },
    { id: expect.stringMatching(UUID), text: 'Use my location', today: TODAY, location },
    { id: expect.stringMatching(UUID), text: 'And on Saturday?', today: TODAY, location },
  ]);
});

test('names the two ways out when the browser does not share the location', async ({ page }) => {
  const requests = await mockAssistant(page, [
    answer('I need your location or a place.', { needsLocation: true }),
  ]);
  await page.goto('/');
  await ask(page, 'What should I wear tomorrow?');
  await expect(page.getByTestId('assistant-share-location')).toBeVisible();

  await page.getByTestId('assistant-share-location').click();

  await expect(page.getByTestId('assistant-location-notice')).toContainText(
    'Allow location access for this site in the browser and try again, or name a place in your question.',
  );
  await expect(page.getByTestId('assistant-share-location')).toBeVisible();
  await expect(page.getByTestId('assistant-message-user')).toHaveCount(1);
  expect(requests).toHaveLength(1);
});
