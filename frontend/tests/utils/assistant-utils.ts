import type { Page } from '@playwright/test';
import type { components } from '../../src/api/schema.gen';

type AssistantConversation = components['schemas']['AssistantConversation'];

/**
 * Answer the read of the conversation, which the chat on the home page shows, with none. A mock
 * of `POST /api/assistant/messages` registered after it takes the requests first, so it passes
 * the reads on with `route.fallback()`. Unmocked, the read goes through the dev server's proxy to
 * a backend running on :8000, whose 401 to the test's sign-in brings back the start screen.
 */
export const mockEmptyConversation = async (page: Page): Promise<void> => {
  const conversation: AssistantConversation = { messages: [] };
  await page.route('**/api/assistant/messages', (route) =>
    route.request().method() === 'GET' ? route.fulfill({ json: conversation }) : route.fallback(),
  );
};
