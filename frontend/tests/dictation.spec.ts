import { randomUUID } from 'node:crypto';
import { expect, type Page, type Request, test } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import { makeToken, storeAccountToken } from './utils/account-utils';
import { mockEmptyConversation } from './utils/assistant-utils';
import { makeApiItem } from './utils/item-utils';
import { mockNoTrials } from './utils/trial-utils';

type TranscriptionResponse = components['schemas']['TranscriptionResponse'];
type ErrorResponse = components['schemas']['ErrorResponse'];
type ErrorCode = ErrorResponse['error']['code'];
type ItemListResponse = components['schemas']['ItemListResponse'];
type DeclutteringSession = components['schemas']['DeclutteringSession'];
type DeclutteringSessionSummary = components['schemas']['DeclutteringSessionSummary'];
type DeclutteringSessionList = components['schemas']['DeclutteringSessionList'];
type BeforeYouBuySession = components['schemas']['BeforeYouBuySession'];

// Chromium's fake microphone, which plays a beep, with the permission granted
test.use({
  launchOptions: {
    args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'],
  },
  permissions: ['microphone'],
});

const TOKEN = makeToken();
const COAT = makeApiItem('Grey wool coat', { category: 'clothing', colors: ['gray'] });
const PARKA = makeApiItem('Green parka', { category: 'clothing', colors: ['green'] });
const USAGE = {
  model: 'openai/gpt-4o-mini-transcribe',
  promptTokens: 70,
  completionTokens: 12,
  totalTokens: 82,
  costCents: 0.0148,
};
const UNAVAILABLE_MESSAGE = 'Dictation is unavailable right now. Try again later.';

const DECLUTTERING_SUMMARY: DeclutteringSessionSummary = {
  id: randomUUID(),
  status: 'open',
  outcome: null,
  createdAt: Date.now(),
  updatedAt: Date.now(),
  target: {
    itemId: COAT.id,
    replacements: [
      {
        itemId: PARKA.id,
        matches: [
          { function: 'keeps warm', replacementFunction: 'keeps warm in winter', similarity: 0.91 },
        ],
      },
    ],
    assessment: {
      verdict: 'tentative',
      why: 'The parka keeps you as warm, but it is not as smart.',
      covered: [{ function: 'keeps warm', replacementIds: [PARKA.id] }],
      uncovered: [],
      doubt: null,
    },
  },
};

const DECLUTTERING_SESSION: DeclutteringSession = {
  ...DECLUTTERING_SUMMARY,
  messages: [
    {
      text: 'Start the session.',
      turn: {
        reply: 'Your parka covers what the coat does. When did you last wear the coat?',
        question: null,
        savedNotes: [],
        trials: [],
      },
      usage: null,
    },
  ],
};

const BEFORE_YOU_BUY_SESSION: BeforeYouBuySession = {
  id: randomUUID(),
  status: 'open',
  outcome: null,
  createdAt: Date.now(),
  updatedAt: Date.now(),
  thing: {
    name: 'Espresso machine',
    notes: ['A compact espresso machine.'],
    category: 'kitchen',
    colors: ['silver'],
    purchasePrice: 250,
    functions: ['makes espresso'],
  },
  thumbnail: null,
  messages: [
    {
      text: 'Start the session.',
      turn: {
        reply: 'What would it make that you cannot make now?',
        itemIds: [],
        sources: [],
        question: null,
      },
      usage: null,
    },
  ],
};

type Transcription = { status: number; json: TranscriptionResponse | ErrorResponse };

const transcribed = (text: string): Transcription => ({
  status: 200,
  json: { text, usage: USAGE },
});

const failed = (status: number, code: ErrorCode): Transcription => ({
  status,
  json: { error: { code, message: 'Developer text that the UI never shows.' }, usage: null },
});

/** A promise that the test resolves when it wants. */
const deferred = () => {
  let resolve = () => {};
  const promise = new Promise<void>((done) => {
    resolve = done;
  });
  return { promise, resolve };
};

/**
 * Answer each transcription with the next of `results`, once `hold` resolves, and keep the
 * requests as they arrive.
 */
const mockTranscription = async (
  page: Page,
  results: Transcription[],
  hold: Promise<void> = Promise.resolve(),
): Promise<Request[]> => {
  const requests: Request[] = [];
  const pending = [...results];
  await page.route('**/api/transcribe', async (route) => {
    requests.push(route.request());
    const next = pending.shift();
    if (next === undefined) throw new Error('The test mocked fewer transcriptions than it sent');
    await hold;
    // A transcription that the person cancelled took its request with it.
    await route.fulfill(next).catch(() => undefined);
  });
  return requests;
};

/** Keep the messages that the chat sends, which dictation never does. */
const watchSentMessages = async (page: Page): Promise<string[]> => {
  const sent: string[] = [];
  await page.route('**/api/assistant/messages', (route) => {
    if (route.request().method() !== 'POST') return route.fallback();
    sent.push(route.request().postData() ?? '');
    return route.abort();
  });
  return sent;
};

type MicrophoneWindow = Window & { microphoneStreams: MediaStream[] };

/** Keep the streams that the page gets from the microphone, so that a test can see them stop. */
const watchMicrophone = (page: Page) =>
  page.addInitScript(() => {
    const streams: MediaStream[] = [];
    (window as unknown as MicrophoneWindow).microphoneStreams = streams;
    const getUserMedia = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
    navigator.mediaDevices.getUserMedia = async (constraints) => {
      const stream = await getUserMedia(constraints);
      streams.push(stream);
      return stream;
    };
  });

/** How many streams the page got from the microphone, and how many of their tracks still run. */
const microphone = (page: Page) =>
  page.evaluate(() => {
    const streams = (window as unknown as MicrophoneWindow).microphoneStreams;
    const tracks = streams.flatMap((stream) => stream.getTracks());
    return {
      streams: streams.length,
      live: tracks.filter((track) => track.readyState === 'live').length,
    };
  });

/** Record a little longer than the shortest recording that dictation sends, then stop. */
const dictate = async (page: Page) => {
  await page.getByTestId('dictation-start').click();
  await expect(page.getByTestId('dictation-status')).toContainText('Recording');
  await page.waitForTimeout(1_100);
  await page.getByTestId('dictation-stop').click();
};

test.beforeEach(async ({ page }) => {
  await storeAccountToken(page, TOKEN);
  await watchMicrophone(page);
  const catalog: ItemListResponse = { items: [COAT, PARKA] };
  await page.route('**/api/items', (route) => route.fulfill({ json: catalog }));
  await mockNoTrials(page);
  await mockEmptyConversation(page);
});

test('puts the dictated text after the draft, for the person to edit and send', async ({
  page,
}) => {
  const requests = await mockTranscription(page, [transcribed('wool socks with these boots?')]);
  const sent = await watchSentMessages(page);
  await page.goto('/');
  const input = page.getByTestId('assistant-input');
  await input.fill('Can I wear');

  await page.getByTestId('dictation-start').click();
  await expect(page.getByTestId('dictation-status')).toContainText('0:00 of 2:00');
  await expect(page.getByTestId('dictation-status')).toContainText('0:01 of 2:00');
  await page.getByTestId('dictation-stop').click();

  await expect(input).toHaveValue('Can I wear wool socks with these boots?');
  await expect(page.getByTestId('dictation-status')).toHaveCount(0);
  await expect(page.getByTestId('assistant-send')).toBeEnabled();
  expect(sent).toEqual([]);
  // The microphone is off once the recording stops.
  await expect.poll(() => microphone(page)).toEqual({ streams: 1, live: 0 });

  // One request, with the recording as Chromium records it: WebM, which the backend tells by its
  // first bytes
  expect(requests).toHaveLength(1);
  expect(requests[0].method()).toBe('POST');
  expect(requests[0].headers()['content-type']).toMatch(/^multipart\/form-data; boundary=/);
  const body = requests[0].postDataBuffer() ?? Buffer.alloc(0);
  expect(body.includes('name="audio"')).toBe(true);
  expect(body.includes('Content-Type: audio/webm')).toBe(true);
  expect(body.includes(Buffer.from([0x1a, 0x45, 0xdf, 0xa3]))).toBe(true);
});

test('keeps what the person types while the recording is transcribed', async ({ page }) => {
  const answer = deferred();
  await mockTranscription(page, [transcribed('Do I need boots?')], answer.promise);
  await page.goto('/');
  const input = page.getByTestId('assistant-input');

  await dictate(page);
  await expect(page.getByTestId('dictation-status')).toContainText('Transcribing…');
  // A recording goes to transcription once, so the next waits for its text.
  await expect(page.getByTestId('dictation-start')).toBeDisabled();
  await input.fill('Rain tomorrow.');
  answer.resolve();

  await expect(input).toHaveValue('Rain tomorrow. Do I need boots?');
  await expect(page.getByTestId('dictation-start')).toBeEnabled();
});

test('cancelling a recording sends nothing and turns the microphone off', async ({ page }) => {
  const requests = await mockTranscription(page, [transcribed('Is it cold?')]);
  await page.goto('/');
  const input = page.getByTestId('assistant-input');
  await input.fill('Riga.');

  await page.getByTestId('dictation-start').click();
  await expect(page.getByTestId('dictation-status')).toContainText('0:01 of 2:00');
  await page.getByTestId('dictation-cancel').click();
  await expect(page.getByTestId('dictation-status')).toHaveCount(0);
  await expect.poll(() => microphone(page)).toEqual({ streams: 1, live: 0 });

  // The next dictation sends its own recording, the only one sent.
  await dictate(page);
  await expect(input).toHaveValue('Riga. Is it cold?');
  expect(requests).toHaveLength(1);
  await expect.poll(() => microphone(page)).toEqual({ streams: 2, live: 0 });
});

test('drops a transcription that the person cancelled', async ({ page }) => {
  const answer = deferred();
  const requests = await mockTranscription(
    page,
    [transcribed('Too late.'), transcribed('Is it cold?')],
    answer.promise,
  );
  await page.goto('/');
  const input = page.getByTestId('assistant-input');
  await input.fill('Riga.');

  await dictate(page);
  await expect(page.getByTestId('dictation-status')).toContainText('Transcribing…');
  await page.getByTestId('dictation-cancel').click();
  await expect(page.getByTestId('dictation-status')).toHaveCount(0);
  answer.resolve();

  await dictate(page);
  await expect(input).toHaveValue('Riga. Is it cold?');
  await expect(page.getByTestId('dictation-error')).toHaveCount(0);
  expect(requests).toHaveLength(2);
});

for (const { name, message } of [
  {
    name: 'NotAllowedError',
    message: "Microphone access is blocked. Allow it in your browser's site settings to dictate.",
  },
  { name: 'NotFoundError', message: 'No microphone was found. Connect one and try again.' },
  {
    name: 'NotReadableError',
    message: "The microphone couldn't start. Close other apps that use it and try again.",
  },
]) {
  test(`says why the microphone did not start: ${name}`, async ({ page }) => {
    await page.addInitScript((errorName) => {
      navigator.mediaDevices.getUserMedia = () =>
        Promise.reject(new DOMException('Refused by the test.', errorName));
    }, name);
    const requests = await mockTranscription(page, []);
    await page.goto('/');
    const input = page.getByTestId('assistant-input');
    await input.fill('Riga.');

    await page.getByTestId('dictation-start').click();
    await expect(page.getByTestId('dictation-error')).toHaveText(message);
    await expect(page.getByTestId('dictation-start')).toBeEnabled();
    await expect(input).toHaveValue('Riga.');
    // Typing puts the message away.
    await input.press('End');
    await input.pressSequentially(' Cold?');
    await expect(page.getByTestId('dictation-error')).toHaveCount(0);
    await expect(input).toHaveValue('Riga. Cold?');
    expect(requests).toHaveLength(0);
  });
}

test('says so when the browser cannot record', async ({ page }) => {
  await page.addInitScript(() => Reflect.deleteProperty(window, 'MediaRecorder'));
  await page.goto('/');

  await page.getByTestId('dictation-start').click();
  await expect(page.getByTestId('dictation-error')).toHaveText(
    "This browser can't record audio here. Type your message instead.",
  );
  // The microphone was never asked for.
  expect(await microphone(page)).toEqual({ streams: 0, live: 0 });
});

test('says so when the recording holds no speech, and keeps the draft', async ({ page }) => {
  await mockTranscription(page, [transcribed('')]);
  await page.goto('/');
  const input = page.getByTestId('assistant-input');
  await input.fill('Riga.');

  await dictate(page);
  await expect(page.getByTestId('dictation-error')).toHaveText(
    'No speech was recognized. Try again closer to the microphone.',
  );
  await expect(input).toHaveValue('Riga.');
});

for (const { status, code, message } of [
  { status: 502, code: 'provider_error', message: UNAVAILABLE_MESSAGE },
  { status: 504, code: 'provider_timeout', message: UNAVAILABLE_MESSAGE },
  {
    status: 413,
    code: 'audio_too_large',
    message: 'The recording is too large. Record a shorter message.',
  },
  {
    status: 415,
    code: 'unsupported_audio',
    message: "Dictation can't read the audio that this browser records. Type your message instead.",
  },
] as const) {
  test(`keeps the draft when the transcription fails: ${code}`, async ({ page }) => {
    await mockTranscription(page, [failed(status, code)]);
    await page.goto('/');
    const input = page.getByTestId('assistant-input');
    await input.fill('Riga.');

    await dictate(page);
    await expect(page.getByTestId('dictation-error')).toHaveText(message);
    await expect(input).toHaveValue('Riga.');
    await expect(page.getByTestId('dictation-start')).toBeEnabled();
    await expect.poll(() => microphone(page)).toEqual({ streams: 1, live: 0 });
  });
}

test('stops at two minutes and transcribes what it recorded', async ({ page }) => {
  await page.clock.install();
  const requests = await mockTranscription(page, [transcribed('A long thought.')]);
  await page.goto('/');

  await page.getByTestId('dictation-start').click();
  await expect(page.getByTestId('dictation-status')).toContainText('0:00 of 2:00');
  // The recorder records in real time, whatever the page's clock says.
  await page.waitForTimeout(500);
  await page.clock.runFor(119_000);
  await expect(page.getByTestId('dictation-status')).toContainText('1:59 of 2:00');
  await page.clock.runFor(1_000);

  await expect(page.getByTestId('assistant-input')).toHaveValue('A long thought.');
  expect(requests).toHaveLength(1);
  await expect.poll(() => microphone(page)).toEqual({ streams: 1, live: 0 });
});

test('dictates in a decluttering session, and leaving it turns the microphone off', async ({
  page,
}) => {
  const list: DeclutteringSessionList = { sessions: [DECLUTTERING_SUMMARY] };
  await page.route('**/api/decluttering/sessions', (route) => route.fulfill({ json: list }));
  await page.route(`**/api/decluttering/sessions/${DECLUTTERING_SESSION.id}`, (route) =>
    route.fulfill({ json: DECLUTTERING_SESSION }),
  );
  const requests = await mockTranscription(page, [transcribed('I wore it last winter.')]);
  await page.goto(`/decluttering/sessions/${DECLUTTERING_SESSION.id}`);
  const input = page.getByTestId('decluttering-session-input');

  await dictate(page);
  await expect(input).toHaveValue('I wore it last winter.');

  await page.getByTestId('dictation-start').click();
  await expect(page.getByTestId('dictation-status')).toContainText('Recording');
  await page.getByTestId('decluttering-session-back-link').click();
  await expect(input).toHaveCount(0);
  await expect.poll(() => microphone(page)).toEqual({ streams: 2, live: 0 });
  expect(requests).toHaveLength(1);
});

test('dictates in a Before you buy session', async ({ page }) => {
  await page.route(`**/api/before-you-buy/sessions/${BEFORE_YOU_BUY_SESSION.id}`, (route) =>
    route.fulfill({ json: BEFORE_YOU_BUY_SESSION }),
  );
  await mockTranscription(page, [transcribed('I make espresso every morning.')]);
  await page.goto(`/before-you-buy/sessions/${BEFORE_YOU_BUY_SESSION.id}`);

  await dictate(page);
  await expect(page.getByTestId('before-you-buy-session-input')).toHaveValue(
    'I make espresso every morning.',
  );
});
