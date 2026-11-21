import { defineConfig } from '@playwright/test';

/**
 * The README's pictures, `npm run screenshots`: the real frontend over a sample written by hand,
 * on a dev server of its own, so that no backend, model or paid call takes part. They are written
 * to `../docs/screenshots/`. The specs in `tests/` are not part of it, nor it of them.
 */
const PORT = 5177;

export default defineConfig({
  testDir: './screenshots',
  outputDir: './test-results/screenshots',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  reporter: 'list',
  use: {
    baseURL: `http://localhost:${PORT}`,
    browserName: 'chromium',
    colorScheme: 'light',
    locale: 'en-US',
    timezoneId: 'UTC',
    contextOptions: { reducedMotion: 'reduce' },
    testIdAttribute: 'data-test-id',
  },
  projects: [
    {
      name: 'desktop',
      use: { viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1.5 },
    },
    {
      name: 'phone',
      use: {
        viewport: { width: 390, height: 844 },
        deviceScaleFactor: 2,
        isMobile: true,
        hasTouch: true,
      },
    },
  ],
  webServer: {
    command: `npm run dev -- --port ${PORT} --strictPort`,
    url: `http://localhost:${PORT}`,
    reuseExistingServer: !process.env.CI,
  },
});
