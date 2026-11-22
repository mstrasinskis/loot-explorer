import { expect, type Page, test } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import { makeSignInSecret, storeSignIn } from './utils/account-utils';
import { HEALTH, mockVersion } from './utils/version-utils';

type AccountResponse = components['schemas']['AccountResponse'];
type ErrorResponse = components['schemas']['ErrorResponse'];
type UsageResponse = components['schemas']['UsageResponse'];

const SECRET = makeSignInSecret();

/** Answer the other reads of Settings: the account, the usage, no notes and no passkeys. */
const mockSettings = async (page: Page): Promise<void> => {
  const account: AccountResponse = {
    createdAt: Date.UTC(2026, 8, 24, 12),
    itemCount: 3,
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
    privacy: { requestCount: 0, totalTokens: 0, totalCents: 0 },
  };
  await page.route('**/api/accounts/me', (route) => route.fulfill({ json: account }));
  await page.route('**/api/usage', (route) => route.fulfill({ json: usage }));
  await page.route('**/api/profile', (route) => route.fulfill({ json: { notes: [] } }));
  await page.route('**/api/passkeys', (route) => route.fulfill({ json: { passkeys: [] } }));
};

test.beforeEach(async ({ page }) => {
  await storeSignIn(page, SECRET);
  await mockSettings(page);
});

test('shows the version with a link to its source, read without the sign-in', async ({ page }) => {
  await mockVersion(page);
  const sentRequest = page.waitForRequest('**/api/health');

  await page.goto('/settings');

  await expect(page.getByTestId('settings-version')).toHaveText(HEALTH.version);
  const link = page.getByTestId('settings-source-link');
  await expect(link).toHaveAttribute('href', HEALTH.sourceUrl);
  await expect(link).toHaveAttribute('target', '_blank');
  await expect(link).toHaveAttribute('rel', 'noopener noreferrer');
  await expect(link).toHaveAccessibleName('Source code (opens in a new tab)');
  // The health check needs no sign-in, so its request carries none.
  expect((await sentRequest).headers().authorization).toBeUndefined();
});

test('keeps the rest of Settings when the version cannot be read, and reads it again', async ({
  page,
}) => {
  test.slow();
  const failure: ErrorResponse = {
    error: { code: 'provider_error', message: 'Developer text that the UI never shows.' },
    usage: null,
  };
  let healthy = false;
  await page.route('**/api/health', (route) =>
    healthy ? route.fulfill({ json: HEALTH }) : route.fulfill({ status: 503, json: failure }),
  );

  await page.goto('/settings');

  // The query client retries a 5xx three times before the error shows.
  const error = page.getByTestId('settings-version-error');
  await expect(error).toContainText("Couldn't read the version.", { timeout: 15_000 });
  await expect(page.getByTestId('settings-account-name')).toHaveText('Sam');
  await expect(page.getByTestId('settings-source-link')).toHaveCount(0);

  healthy = true;
  await error.getByRole('button', { name: 'Try again' }).click();

  await expect(page.getByTestId('settings-version')).toHaveText(HEALTH.version);
  await expect(error).toHaveCount(0);
});
