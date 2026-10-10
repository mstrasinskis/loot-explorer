import { expect, type Page, test } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import { makeToken, storeAccountToken } from './utils/account-utils';
import { makeApiItem } from './utils/item-utils';

type AssistantRequest = components['schemas']['AssistantRequest'];
type AssistantResponse = components['schemas']['AssistantResponse'];
type ErrorResponse = components['schemas']['ErrorResponse'];
type ItemListResponse = components['schemas']['ItemListResponse'];

const TOKEN = makeToken();
const BOOTS = makeApiItem('Brown Chelsea boots', { category: 'footwear', colors: ['brown'] });
const USAGE = {
  model: 'openai/gpt-5.6-luna',
  promptTokens: 312,
  completionTokens: 60,
  totalTokens: 372,
  costCents: 0.030024,
};
const UNAVAILABLE_MESSAGE = 'The assistant is unavailable right now. Try again later.';

const answer = (reply: string, fields: Partial<AssistantResponse> = {}): AssistantResponse => ({
  reply,
  question: null,
  items: [],
  sources: [],
  toolCalls: [],
  usage: USAGE,
  ...fields,
});

const errorResponse: ErrorResponse = {
  error: { code: 'provider_error', message: 'Developer text that the UI never shows.' },
  usage: null,
};

const notFoundResponse: ErrorResponse = {
  error: { code: 'not_found', message: 'Developer text that the UI never shows.' },
  usage: null,
};

/** Answer each request with the next of `answers`, and keep the requests as they arrive. */
const mockAssistant = async (
  page: Page,
  answers: { status?: number; json: AssistantResponse | ErrorResponse }[],
): Promise<AssistantRequest[]> => {
  const requests: AssistantRequest[] = [];
  const pending = [...answers];
  await page.route('**/api/assistant/messages', (route) => {
    requests.push(route.request().postDataJSON() as AssistantRequest);
    const next = pending.shift();
    if (next === undefined) throw new Error('The test mocked fewer answers than it sent');
    return route.fulfill({ status: next.status ?? 200, json: next.json });
  });
  return requests;
};

const ask = async (page: Page, text: string): Promise<void> => {
  await page.getByTestId('assistant-input').fill(text);
  await page.getByTestId('assistant-send').click();
};

test.beforeEach(async ({ page }) => {
  await storeAccountToken(page, TOKEN);
  // The chat reads the catalog for the thumbnails of the cited items.
  const catalog: ItemListResponse = { items: [BOOTS] };
  await page.route('**/api/items', (route) => route.fulfill({ json: catalog }));
});

test('shows the answer with its items, sources and tool calls, and sends the whole conversation', async ({
  page,
}) => {
  const requests = await mockAssistant(page, [
    {
      json: answer('Your Brown Chelsea boots want a leather conditioner.', {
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
    },
    { json: answer('Which boots do you mean?', { question: 'The Chelsea boots, or others?' }) },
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
  expect(await request.headerValue('authorization')).toBe(`Bearer ${TOKEN}`);

  await ask(page, 'And how often?');

  await expect(page.getByTestId('assistant-message-assistant')).toHaveCount(2);
  await expect(page.getByTestId('assistant-question')).toContainText(
    'The Chelsea boots, or others?',
  );
  expect(requests).toEqual([
    { messages: [{ role: 'user', content: 'How do I care for my boots?' }] },
    {
      messages: [
        { role: 'user', content: 'How do I care for my boots?' },
        { role: 'assistant', content: 'Your Brown Chelsea boots want a leather conditioner.' },
        { role: 'user', content: 'And how often?' },
      ],
    },
  ]);
});

test('shows a progress line and disables the input while a request runs', async ({ page }) => {
  let release = (): void => {};
  const released = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route('**/api/assistant/messages', async (route) => {
    await released;
    await route.fulfill({ json: answer('Two items.') });
  });
  await page.goto('/');

  await ask(page, 'What do I own?');

  await expect(page.getByTestId('assistant-progress')).toBeVisible();
  await expect(page.getByTestId('assistant-input')).toBeDisabled();
  await expect(page.getByTestId('assistant-send')).toBeDisabled();

  release();

  await expect(page.getByTestId('assistant-message-assistant')).toContainText('Two items.');
  await expect(page.getByTestId('assistant-progress')).toHaveCount(0);
  await expect(page.getByTestId('assistant-input')).toBeEnabled();
});

test('shows a failed request with a retry button that sends the conversation again', async ({
  page,
}) => {
  const requests = await mockAssistant(page, [
    { status: 502, json: errorResponse },
    { json: answer('Two items.') },
  ]);
  await page.goto('/');

  await ask(page, 'What do I own?');

  const error = page.getByTestId('assistant-error');
  await expect(error).toContainText(UNAVAILABLE_MESSAGE);
  await expect(page.getByTestId('assistant-message-assistant')).toHaveCount(0);

  await page.getByTestId('assistant-error-retry-button').click();

  await expect(page.getByTestId('assistant-message-assistant')).toContainText('Two items.');
  await expect(error).toHaveCount(0);
  expect(requests).toEqual([
    { messages: [{ role: 'user', content: 'What do I own?' }] },
    { messages: [{ role: 'user', content: 'What do I own?' }] },
  ]);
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
    {
      json: answer('You have Brown Chelsea boots and White sneakers.', {
        items: [BOOTS, sneakers].map(({ id, name }) => ({ id, name })),
      }),
    },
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
