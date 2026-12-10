import { randomUUID } from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { defineConfig, devices } from '@playwright/test';

/**
 * The built app against the real backend, `npm run test:built`, with nothing mocked: the backend
 * serves `dist/`, which `npm run build` writes first, under the site's Content Security Policy,
 * as the image does. The specs in `tests/` are not part of it, nor it of them.
 *
 * The backend runs over a data directory of its own for each run, with a made-up OpenRouter key
 * and OpenRouter's address on a port where nothing listens, so that no request spends credits.
 * `backend/.env` is read too, where an empty value unsets nothing, so every setting that could
 * change the run is set here to a value of its own.
 */
const PORT = 8011;
const BASE_URL = `http://localhost:${PORT}`;
// The discard port, on which nothing listens
const NOWHERE = 'http://127.0.0.1:9';

/**
 * The run's value of the variable `name`, made by `make` in the main process. Playwright reads
 * this file again in each worker, which inherits the main process's environment, so a run makes
 * each value once, and the spec reads them.
 */
const runValue = (name: string, make: () => string): string => {
  const value = process.env[name] ?? make();
  process.env[name] = value;
  return value;
};
const DATA_DIR = runValue('LOOT_BUILT_DATA_DIR', () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'loot-explorer-built-'));
  process.on('exit', () => fs.rmSync(directory, { recursive: true, force: true }));
  return directory;
});
const SIGNUP_PASSWORD = runValue('LOOT_BUILT_SIGNUP_PASSWORD', () => `sign-up ${randomUUID()}`);

export default defineConfig({
  testDir: './tests-built',
  outputDir: './test-results/built',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  reporter: 'list',
  use: {
    baseURL: BASE_URL,
    trace: 'on-first-retry',
    testIdAttribute: 'data-test-id',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
    {
      // WebKit at a phone's size, with touch
      name: 'phone',
      use: { ...devices['iPhone 15'] },
    },
  ],
  webServer: {
    command: `uv run alembic upgrade head && uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port ${PORT} --no-access-log`,
    cwd: path.resolve(import.meta.dirname, '../backend'),
    url: `http://127.0.0.1:${PORT}/api/health`,
    reuseExistingServer: false,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 5000 },
    env: {
      STATIC_DIR: path.resolve(import.meta.dirname, 'dist'),
      DATA_DIR,
      BASE_URL,
      // Made up, and of no key's format, so that the secret scan stays quiet
      OPENROUTER_API_KEY: 'made-up-openrouter-key',
      OPENROUTER_BASE_URL: `${NOWHERE}/api/v1`,
      // Set, because a .env's sign-up password would refuse a creation without it, and every
      // project creates its own catalog
      SIGNUP_PASSWORD,
      // No model runs, so nothing is traced, and with a .env's LangSmith key nothing could leave.
      LANGSMITH_ENDPOINT: NOWHERE,
    },
  },
});
