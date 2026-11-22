import { readFile } from 'node:fs/promises';
import { expect, type Page, type Route, test } from '@playwright/test';
import type { components } from '../src/api/schema.gen';
import { mockEmptyConversation } from './utils/assistant-utils';
import { makeSignInSecret, storeSignIn } from './utils/account-utils';
import { makeApiItem } from './utils/item-utils';
import { mockVersion } from './utils/version-utils';

type AccountResponse = components['schemas']['AccountResponse'];
type ApiItem = components['schemas']['Item'];
type CatalogImport = components['schemas']['CatalogImport'];
type ErrorCode = components['schemas']['ErrorDetail']['code'];
type ErrorResponse = components['schemas']['ErrorResponse'];
type Profile = components['schemas']['Profile'];
type UsageResponse = components['schemas']['UsageResponse'];

const SECRET = makeSignInSecret();
const CREATED_AT = Date.UTC(2026, 8, 24, 12);
// What the frontend sends as it is: it never reads the archive.
const ARCHIVE = Buffer.from('PK\u0005\u0006 the bytes of an archive', 'latin1');
const FILE_NAME = 'loot-explorer-catalog-2026-11-20.zip';

const apiError = (code: ErrorCode): ErrorResponse => ({
  error: { code, message: 'Developer text that the UI never shows.' },
  usage: null,
});

const mug = makeApiItem('Travel mug', { creationTime: CREATED_AT });
const lamp = makeApiItem('Desk lamp', { creationTime: CREATED_AT + 1 });
const tote = makeApiItem('Canvas tote bag', { creationTime: CREATED_AT + 2 });
// The lamp again, as an import of the same file twice leaves it
const lampAgain = makeApiItem('Desk lamp', { creationTime: CREATED_AT + 3 });

type Server = { items: ApiItem[]; notes: Profile['notes'] };

/**
 * Answer the reads of the home page, the catalog page and Settings from `server`, which a test
 * changes as an import would: the catalog, the account with its count, the usage, the notes about
 * the person, no passkeys and the version.
 */
const mockServer = async (page: Page, server: Server): Promise<void> => {
  await mockEmptyConversation(page);
  await page.route('**/api/items', (route) => route.fulfill({ json: { items: server.items } }));
  await page.route(/\/api\/items\/[^/]+\/(thumbnail|photo)$/, (route) =>
    route.fulfill({ status: 404, json: apiError('not_found') }),
  );
  await page.route('**/api/accounts/me', (route) => {
    const account: AccountResponse = {
      createdAt: CREATED_AT,
      itemCount: server.items.length,
      name: 'Sam',
      signedInBy: 'password',
      chatMode: 'quick',
    };
    return route.fulfill({ json: account });
  });
  const usage: UsageResponse = {
    requestCount: 0,
    totalTokens: 0,
    totalCents: 0,
    firstRequestAt: null,
    lastRequestAt: null,
    transcription: { requestCount: 0, totalTokens: 0, totalCents: 0 },
    privacy: { requestCount: 0, totalTokens: 0, totalCents: 0 },
  };
  await page.route('**/api/usage', (route) => route.fulfill({ json: usage }));
  await page.route('**/api/profile', (route) => route.fulfill({ json: { notes: server.notes } }));
  await page.route('**/api/passkeys', (route) => route.fulfill({ json: { passkeys: [] } }));
  await mockVersion(page);
};

const note = (text: string): Profile['notes'][number] => ({
  text,
  source: 'user',
  relatedItemId: null,
  createdAt: CREATED_AT,
});

type SentImport = { body: Buffer | null; authorization: string | undefined; search: string };

/** Answer the imports with `answer`, after `release` when given, keeping what each sent. */
const mockImport = async (
  page: Page,
  answer: (route: Route) => Promise<void>,
  release?: Promise<void>,
): Promise<SentImport[]> => {
  const sent: SentImport[] = [];
  // A glob would miss the query string of *Replace catalog*.
  await page.route(/\/api\/catalog\/import(\?|$)/, async (route) => {
    const request = route.request();
    sent.push({
      body: request.postDataBuffer(),
      authorization: request.headers().authorization,
      search: new URL(request.url()).search,
    });
    await release;
    await answer(route);
  });
  return sent;
};

/** Choose `ARCHIVE` in the file chooser that *Import*, or *Replace catalog*, opens. */
const chooseArchive = async (
  page: Page,
  button: 'settings-import-button' | 'settings-replace-button' = 'settings-import-button',
): Promise<void> => {
  const [chooser] = await Promise.all([
    page.waitForEvent('filechooser'),
    page.getByTestId(button).click(),
  ]);
  await chooser.setFiles({ name: FILE_NAME, mimeType: 'application/zip', buffer: ARCHIVE });
};

const openFromMenu = async (page: Page, link: 'settings-link' | 'catalog-link') => {
  await page.getByTestId('app-menu-button').click();
  await page.getByTestId(link).click();
};

test.beforeEach(async ({ page }) => {
  await storeSignIn(page, SECRET);
});

test('exports the catalog as a ZIP file that the browser saves', async ({ page }) => {
  await mockServer(page, { items: [mug], notes: [] });
  await page.clock.setFixedTime(new Date(2026, 10, 21, 12));
  const exports: { authorization: string | undefined; search: string }[] = [];
  await page.route('**/api/catalog/export', (route) => {
    exports.push({
      authorization: route.request().headers().authorization,
      search: new URL(route.request().url()).search,
    });
    return route.fulfill({ contentType: 'application/zip', body: ARCHIVE });
  });

  await page.goto('/settings');
  const exportButton = page.getByTestId('settings-export-button');
  const [download] = await Promise.all([page.waitForEvent('download'), exportButton.click()]);

  expect(download.suggestedFilename()).toBe('loot-explorer-catalog-2026-11-21.zip');
  expect(await readFile(await download.path())).toEqual(ARCHIVE);
  // The sign-in goes in its header, and nothing in the URL.
  expect(exports).toEqual([{ authorization: `Bearer ${SECRET}`, search: '' }]);
  await expect(exportButton).toHaveText('Export catalog');
  await expect(exportButton).toBeEnabled();
});

test('shows an alert when the export fails', async ({ page }) => {
  await mockServer(page, { items: [mug], notes: [] });
  await page.route('**/api/catalog/export', (route) => route.fulfill({ status: 500 }));

  await page.goto('/settings');
  await page.getByTestId('settings-export-button').click();

  await expect(page.getByTestId('app-dialog-title')).toHaveText('Export failed');
  await expect(page.getByTestId('app-dialog-message')).toHaveText(
    'The catalog could not be exported. Please try again.',
  );
});

test('imports a file after the confirmation, and every screen shows what it added', async ({
  page,
}) => {
  const server: Server = { items: [mug], notes: [note('I cycle to work.')] };
  await mockServer(page, server);
  const { promise: released, resolve: release } = Promise.withResolvers<void>();
  const added: CatalogImport = {
    items: 2,
    personNotes: 1,
    embedded: true,
    usage: {
      model: 'an-embedding-model',
      promptTokens: 24,
      completionTokens: 0,
      totalTokens: 24,
      costCents: 0.0123,
    },
  };
  const imports = await mockImport(
    page,
    (route) => {
      server.items = [...server.items, lamp, tote];
      server.notes = [...server.notes, note('I work from home on Fridays.')];
      return route.fulfill({ json: added });
    },
    released,
  );

  // The catalog page first, so that the catalog is in the app's cache before the import.
  await page.goto('/things');
  await expect(page.getByTestId('catalog-count')).toHaveText('1 thing');
  await openFromMenu(page, 'settings-link');
  await expect(page.getByTestId('settings-account-item-count')).toHaveText('1 thing');
  await expect(page.getByTestId('settings-profile-note-input-1')).toHaveValue('I cycle to work.');
  await chooseArchive(page);

  await expect(page.getByTestId('app-dialog-title')).toHaveText('Import this catalog?');
  await expect(page.getByTestId('app-dialog-message')).toContainText(FILE_NAME);
  await expect(page.getByTestId('app-dialog-message')).toContainText('spends AI credits');
  await page.getByTestId('app-dialog-confirm-button').click();

  const importButton = page.getByTestId('settings-import-button');
  await expect(importButton).toHaveText('Importing…');
  await expect(importButton).toBeDisabled();
  release();

  await expect(page.getByTestId('settings-catalog-status')).toHaveText(
    'Added 2 things and 1 note about you · 0.0123 ¢',
  );
  await expect(importButton).toHaveText('Import');
  expect(imports).toHaveLength(1);
  expect(imports[0].body).toEqual(ARCHIVE);
  expect(imports[0].authorization).toBe(`Bearer ${SECRET}`);
  expect(imports[0].search).toBe('');
  // The account's count and the notes about the person, read again.
  await expect(page.getByTestId('settings-account-item-count')).toHaveText('3 things');
  await expect(page.getByTestId('settings-profile-note-input-2')).toHaveValue(
    'I work from home on Fridays.',
  );
  // And the catalog, without a reload.
  await openFromMenu(page, 'catalog-link');
  await expect(page.getByTestId('catalog-count')).toHaveText('3 things');
  await expect(page.getByTestId('catalog-tile-name')).toHaveText([
    'Canvas tote bag',
    'Desk lamp',
    'Travel mug',
  ]);
});

test('sends nothing when the confirmation is cancelled', async ({ page }) => {
  await mockServer(page, { items: [mug], notes: [] });
  const imports = await mockImport(page, (route) => route.fulfill({ status: 500 }));

  await page.goto('/settings');
  await chooseArchive(page);
  await page.getByTestId('app-dialog-cancel-button').click();

  await expect(page.getByTestId('app-dialog')).toBeHidden();
  await expect(page.getByTestId('settings-catalog-status')).toBeHidden();
  expect(imports).toEqual([]);
});

test('keeps the notes being typed when an import adds notes about the person', async ({ page }) => {
  const server: Server = { items: [], notes: [note('I cycle to work.')] };
  await mockServer(page, server);
  await mockImport(page, (route) => {
    server.notes = [...server.notes, note('I work from home on Fridays.')];
    const added: CatalogImport = { items: 0, personNotes: 1, embedded: true, usage: null };
    return route.fulfill({ json: added });
  });

  await page.goto('/settings');
  const firstNote = page.getByTestId('settings-profile-note-input-1');
  await firstNote.fill('I cycle to work every day.');
  await chooseArchive(page);
  await page.getByTestId('app-dialog-confirm-button').click();

  await expect(page.getByTestId('settings-catalog-status')).toHaveText('Added 1 note about you');
  await expect(firstNote).toHaveValue('I cycle to work every day.');
  await expect(page.getByTestId('settings-profile-note-input-2')).toBeHidden();
});

test('says which things the search misses when their embedding failed', async ({ page }) => {
  await mockServer(page, { items: [], notes: [] });
  await mockImport(page, (route) => {
    const added: CatalogImport = { items: 2, personNotes: 0, embedded: false, usage: null };
    return route.fulfill({ json: added });
  });

  await page.goto('/settings');
  await chooseArchive(page);
  await page.getByTestId('app-dialog-confirm-button').click();

  await expect(page.getByTestId('settings-catalog-status')).toHaveText(
    "Added 2 things. Some of them couldn't be made searchable: the search finds each once you save it again.",
  );
});

test('replaces the catalog after a confirmation of the deletion, and every screen shows the file', async ({
  page,
}) => {
  const server: Server = { items: [mug, lamp, lampAgain], notes: [note('I cycle to work.')] };
  await mockServer(page, server);
  const { promise: released, resolve: release } = Promise.withResolvers<void>();
  const imports = await mockImport(
    page,
    (route) => {
      server.items = [lamp, tote];
      server.notes = [note('I work from home on Fridays.')];
      const replaced: CatalogImport = { items: 2, personNotes: 1, embedded: true, usage: null };
      return route.fulfill({ json: replaced });
    },
    released,
  );

  await page.goto('/things');
  await expect(page.getByTestId('catalog-count')).toHaveText('3 things');
  await openFromMenu(page, 'settings-link');
  await expect(page.getByTestId('settings-account-item-count')).toHaveText('3 things');
  await chooseArchive(page, 'settings-replace-button');

  await expect(page.getByTestId('app-dialog-title')).toHaveText('Replace your catalog?');
  const message = page.getByTestId('app-dialog-message');
  await expect(message).toContainText('Your 3 things and the notes about you are deleted');
  await expect(message).toContainText(FILE_NAME);
  await expect(message).toContainText("This can't be undone.");
  await expect(message).toContainText('spends AI credits');
  const confirm = page.getByTestId('app-dialog-confirm-button');
  await expect(confirm).toHaveText('Replace');
  await confirm.click();

  const replaceButton = page.getByTestId('settings-replace-button');
  const importButton = page.getByTestId('settings-import-button');
  await expect(replaceButton).toHaveText('Replacing…');
  await expect(replaceButton).toBeDisabled();
  await expect(importButton).toHaveText('Import');
  await expect(importButton).toBeDisabled();
  release();

  await expect(page.getByTestId('settings-catalog-status')).toHaveText(
    'Replaced your catalog with 2 things and 1 note about you',
  );
  await expect(replaceButton).toHaveText('Replace catalog');
  await expect(replaceButton).toBeEnabled();
  expect(imports).toEqual([
    { body: ARCHIVE, authorization: `Bearer ${SECRET}`, search: '?replace=true' },
  ]);
  // The notes about the person are the file's alone now.
  await expect(page.getByTestId('settings-account-item-count')).toHaveText('2 things');
  await expect(page.getByTestId('settings-profile-note-input-1')).toHaveValue(
    'I work from home on Fridays.',
  );
  await expect(page.getByTestId('settings-profile-note-input-2')).toBeHidden();
  await openFromMenu(page, 'catalog-link');
  await expect(page.getByTestId('catalog-count')).toHaveText('2 things');
  await expect(page.getByTestId('catalog-tile-name')).toHaveText(['Canvas tote bag', 'Desk lamp']);
});

test('sends nothing when the replacement is cancelled, and Import then adds', async ({ page }) => {
  await mockServer(page, { items: [mug], notes: [] });
  const imports = await mockImport(page, (route) => {
    const added: CatalogImport = { items: 1, personNotes: 0, embedded: true, usage: null };
    return route.fulfill({ json: added });
  });

  await page.goto('/settings');
  await chooseArchive(page, 'settings-replace-button');
  await page.getByTestId('app-dialog-cancel-button').click();

  await expect(page.getByTestId('app-dialog')).toBeHidden();
  expect(imports).toEqual([]);

  // The chooser of *Import* adds, whichever button opened the one before.
  await chooseArchive(page);
  await expect(page.getByTestId('app-dialog-title')).toHaveText('Import this catalog?');
  await page.getByTestId('app-dialog-confirm-button').click();

  await expect(page.getByTestId('settings-catalog-status')).toHaveText('Added 1 thing');
  expect(imports.map(({ search }) => search)).toEqual(['']);
});

test('says the catalog is empty after a file without things or notes replaced it', async ({
  page,
}) => {
  const server: Server = { items: [mug], notes: [] };
  await mockServer(page, server);
  await mockImport(page, (route) => {
    server.items = [];
    const replaced: CatalogImport = { items: 0, personNotes: 0, embedded: true, usage: null };
    return route.fulfill({ json: replaced });
  });

  await page.goto('/settings');
  await chooseArchive(page, 'settings-replace-button');
  await page.getByTestId('app-dialog-confirm-button').click();

  await expect(page.getByTestId('settings-catalog-status')).toHaveText(
    'Replaced your catalog with an empty one.',
  );
  await expect(page.getByTestId('settings-account-item-count')).toHaveText('0 things');
});

test('keeps the catalog shown when the server refuses the file to replace it', async ({ page }) => {
  await mockServer(page, { items: [mug], notes: [] });
  await mockImport(page, (route) =>
    route.fulfill({ status: 400, json: apiError('invalid_catalog') }),
  );

  await page.goto('/settings');
  await chooseArchive(page, 'settings-replace-button');
  await page.getByTestId('app-dialog-confirm-button').click();

  await expect(page.getByTestId('app-dialog-title')).toHaveText('Import failed');
  await expect(page.getByTestId('app-dialog-message')).toContainText('Nothing was imported.');
  await expect(page.getByTestId('settings-catalog-status')).toBeHidden();
  await expect(page.getByTestId('settings-replace-button')).toHaveText('Replace catalog');
  await expect(page.getByTestId('settings-account-item-count')).toHaveText('1 thing');
});

const REFUSALS: [ErrorCode, number, string][] = [
  ['not_an_archive', 400, "This file isn't a catalog that Loot Explorer exported"],
  ['missing_catalog', 400, "This file isn't a catalog that Loot Explorer exported"],
  ['invalid_catalog', 400, 'things or notes that Loot Explorer refuses'],
  ['unsupported_catalog_version', 400, 'a version of Loot Explorer that this one cannot read'],
  ['too_many_notes', 400, 'would be more than 100'],
  ['archive_too_large', 413, 'larger than this server imports'],
  ['request_too_large', 413, 'larger than this server imports'],
];

for (const [code, status, text] of REFUSALS) {
  test(`words the refusal ${code} in an alert`, async ({ page }) => {
    await mockServer(page, { items: [], notes: [] });
    await mockImport(page, (route) => route.fulfill({ status, json: apiError(code) }));

    await page.goto('/settings');
    await chooseArchive(page);
    await page.getByTestId('app-dialog-confirm-button').click();

    await expect(page.getByTestId('app-dialog-title')).toHaveText('Import failed');
    const message = page.getByTestId('app-dialog-message');
    await expect(message).toContainText(text);
    await expect(message).toContainText('Nothing was imported.');
    await expect(page.getByTestId('settings-catalog-status')).toBeHidden();
    await expect(page.getByTestId('settings-import-button')).toHaveText('Import');
  });
}
