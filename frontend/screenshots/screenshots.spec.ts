import path from 'node:path';
import { expect, type Page, type TestInfo, test } from '@playwright/test';
import { makeSignInSecret, storeSignIn } from '../tests/utils/account-utils';
import { uploadPhoto } from '../tests/utils/photo-utils';
import { mockSampleApi } from './sample-api';
import {
  BEFORE_YOU_BUY_SESSION,
  CAPTURE_SCENE,
  DECLUTTERING_CONVERSATION,
  NOW,
  OPEN_ITEM_ID,
} from './sample-data';

const OUTPUT = path.join(import.meta.dirname, '..', '..', 'docs', 'screenshots');

let unknownRequests: string[] = [];

test.beforeEach(async ({ page }) => {
  await page.clock.setFixedTime(NOW);
  await storeSignIn(page, makeSignInSecret());
  unknownRequests = await mockSampleApi(page);
});

/**
 * Wait until the page is still: no request open and none that the sample left unanswered, the fonts
 * and every picture in, nothing loading and no focus.
 */
const settle = async (page: Page): Promise<void> => {
  await page.waitForLoadState('networkidle');
  expect(unknownRequests, 'requests that the sample does not answer').toEqual([]);
  const failedFonts = await page.evaluate(async () => {
    await document.fonts.ready;
    // Only the pictures in the window: a lazy one far below it never loads, nor decodes.
    const inWindow = [...document.images].filter((image) => {
      const { top, bottom, left, right } = image.getBoundingClientRect();
      return bottom > 0 && top < window.innerHeight && right > 0 && left < window.innerWidth;
    });
    await Promise.all(inWindow.map((image) => image.decode().catch(() => undefined)));
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
    return [...document.fonts]
      .filter(({ status }) => status === 'error')
      .map(({ family, weight }) => `${family} ${weight}`);
  });
  // A font that failed to load falls back without a word, and the picture would differ.
  expect(failedFonts, 'fonts that failed to load').toEqual([]);
  await expect(page.locator('.animate-pulse, [aria-busy="true"]')).toHaveCount(0);
};

const scrollTo = async (page: Page, top: number): Promise<void> => {
  await page.evaluate((y) => window.scrollTo({ top: y, behavior: 'instant' }), top);
};

/** The screens that are mostly photographs, which a JPEG holds in a third of a PNG's bytes. */
const PHOTO_SCREENS = new Set(['capture', 'things']);

/** Take the picture of the viewport, named by the screen and the project. */
const shoot = async (page: Page, testInfo: TestInfo, screen: string): Promise<void> => {
  await settle(page);
  const photos = PHOTO_SCREENS.has(screen);
  await page.screenshot({
    path: path.join(OUTPUT, `${screen}-${testInfo.project.name}.${photos ? 'jpg' : 'png'}`),
    ...(photos ? { type: 'jpeg' as const, quality: 90 } : {}),
    animations: 'disabled',
    caret: 'hide',
  });
};

test('assistant', async ({ page }, testInfo) => {
  await page.goto('/');
  await expect(page.getByTestId('assistant-item-card')).toHaveCount(6);
  await shoot(page, testInfo, 'assistant');
});

test('capture', async ({ page }, testInfo) => {
  await page.goto('/capture');
  await uploadPhoto(page, page.getByRole('button', { name: 'Open camera' }), CAPTURE_SCENE);
  await expect(page.getByTestId('capture-needs-a-look')).toBeVisible();
  await shoot(page, testInfo, 'capture');
});

test('things', async ({ page }, testInfo) => {
  const desktop = testInfo.project.name === 'desktop';
  await page.goto(desktop ? `/things/${OPEN_ITEM_ID}` : '/things');
  await shoot(page, testInfo, 'things');
});

test('decluttering', async ({ page }, testInfo) => {
  // The chat after a search for the things that could replace each other, in place of the
  // sample's conversation
  await page.route('**/api/assistant/messages', (route) =>
    route.fulfill({ json: DECLUTTERING_CONVERSATION }),
  );
  await page.goto('/');
  await expect(page.getByTestId('replaceable-group')).toHaveCount(2);
  // The chat opens at its end. The picture shows the request and the first group.
  await settle(page);
  await scrollTo(page, 0);
  await shoot(page, testInfo, 'decluttering');
});

test('before you buy', async ({ page }, testInfo) => {
  await page.goto(`/before-you-buy/sessions/${BEFORE_YOU_BUY_SESSION.id}`);
  await expect(page.getByTestId('before-you-buy-session-question')).toHaveCount(2);
  // The session opens at its last turn. The picture shows the thing at the top.
  await settle(page);
  await scrollTo(page, 0);
  await shoot(page, testInfo, 'before-you-buy');
});
