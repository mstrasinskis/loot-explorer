// Exports golden normalization fixtures for the backend's parity tests.
// It runs the TypeScript normalizers through Vite's SSR loader and writes
// ../backend/tests/fixtures/golden/normalization_cases.json. The frontend keeps normalizing on
// read, so a change to a normalizer on either side regenerates the file and updates the other
// side in the same commit.
//
// Run in frontend/: node scripts/exportNormalizationGolden.mjs

import { writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';

const FRONTEND_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const OUTPUT_FILE = path.resolve(
  FRONTEND_DIR,
  '../backend/tests/fixtures/golden/normalization_cases.json',
);

// What the stubbed Date.now() returns: 2026-09-24T00:00:00Z.
const NOW = 1790208000000;
const CREATION_TIME = 1790121600000; // 2026-09-23T00:00:00Z
const LAST_EDITED_TIME = 1790164800000; // 2026-09-23T12:00:00Z
const PURCHASE_DATE = 1774656000000; // 2026-03-28T00:00:00Z
const ITEM_ID = '3f6c2a8e-5b1d-4c7a-9e2f-8a4b6d1c0e57';
const CONTAINER_ID = '9b2e4f71-0c3a-4d8e-b6f5-2a7c1e9d4b30';

// What recognition returned. The user renamed the item afterwards.
const detectedSnapshot = () => ({
  name: 'Tote bag',
  description: 'A beige canvas tote bag with two long shoulder straps.',
  longDescription: 'A sturdy beige canvas tote bag with two long shoulder straps and an open top.',
  size: 'M',
  tags: ['tote', 'shopping'],
  color: 'beige',
  material: 'canvas',
  weight: 0.3,
  category: 'bags',
  orientation: 'vertical',
});

const baseItem = () => ({
  id: ITEM_ID,
  creationTime: CREATION_TIME,
  lastEditedTime: LAST_EDITED_TIME,
  name: 'Canvas tote bag',
  description: 'A beige canvas tote bag with two long shoulder straps.',
  longDescription: 'A sturdy beige canvas tote bag with two long shoulder straps and an open top.',
  size: 'M',
  tags: ['tote', 'shopping'],
  color: 'beige',
  material: 'canvas',
  purchaseDate: PURCHASE_DATE,
  purchaseDateInput: 'date',
  purchasePrice: 25,
  annualUpkeep: 0,
  annualUsageFrequency: 7,
  usageFrequencyInput: { mode: 'stable' },
  storedIn: CONTAINER_ID,
  isContainer: false,
  isPresent: false,
  category: 'bags',
  weight: 0.3,
  volumeEstimate: {
    dimensionsCm: { width: 40, height: 42, depth: 10 },
    compressibility: 'high',
    confidence: 0.7,
  },
  orientation: 'vertical',
  detected: detectedSnapshot(),
});

const withItem = (changes) => ({ ...baseItem(), ...changes });
const withoutKeys = (value, ...keys) => {
  const copy = { ...value };
  for (const key of keys) delete copy[key];
  return copy;
};
const baseVolume = () => baseItem().volumeEstimate;
const withVolume = (changes) => ({ ...baseVolume(), ...changes });
const withDimensions = (changes) =>
  withVolume({ dimensionsCm: { ...baseVolume().dimensionsCm, ...changes } });
const seasonal = (months) => ({ mode: 'seasonal', months });

const buildCases = ({ categories, orientations, frequencies, compressibilities }) => {
  const cases = [];
  const add = (fn, name, ...args) => cases.push({ function: fn, name, args });

  for (const category of categories) {
    add('normalizeItemCategory', `the category ${category}`, category);
  }
  add('normalizeItemCategory', 'an unknown category', 'gadgets');
  add('normalizeItemCategory', 'a category in another case', 'Bags');
  add('normalizeItemCategory', 'a category with surrounding spaces', ' bags ');
  add('normalizeItemCategory', 'an empty string', '');
  add('normalizeItemCategory', 'null', null);
  add('normalizeItemCategory', 'a number', 3);
  add('normalizeItemCategory', 'a boolean', true);
  add('normalizeItemCategory', 'an array holding a category', ['bags']);

  for (const orientation of orientations) {
    add('normalizeItemOrientation', `the orientation ${orientation}`, orientation);
  }
  add('normalizeItemOrientation', 'an unknown orientation', 'sideways');
  add('normalizeItemOrientation', 'an orientation in another case', 'Vertical');
  add('normalizeItemOrientation', 'an empty string', '');
  add('normalizeItemOrientation', 'null', null);
  add('normalizeItemOrientation', 'a number', 1);

  for (const input of ['unknown', 'date', 'owned-for']) {
    add('normalizePurchaseDateInput', `the input ${input}`, input);
  }
  add('normalizePurchaseDateInput', 'an unknown input', 'someday');
  add('normalizePurchaseDateInput', 'an input in another case', 'Unknown');
  add('normalizePurchaseDateInput', 'an input with an underscore', 'owned_for');
  add('normalizePurchaseDateInput', 'null', null);
  add('normalizePurchaseDateInput', 'a number', 0);

  add('normalizeItemIsPresent', 'true', true);
  add('normalizeItemIsPresent', 'false', false);
  add('normalizeItemIsPresent', 'the string true', 'true');
  add('normalizeItemIsPresent', 'the number 1', 1);
  add('normalizeItemIsPresent', 'null', null);

  add('normalizeItemPurchasePrice', 'a price', 25, false);
  add('normalizeItemPurchasePrice', 'a fractional price', 19.99, false);
  add('normalizeItemPurchasePrice', 'a zero price', 0, false);
  add('normalizeItemPurchasePrice', 'a negative price', -10, false);
  add('normalizeItemPurchasePrice', 'a slightly negative price', -0.01, false);
  add('normalizeItemPurchasePrice', 'a huge price', 1e21, false);
  add('normalizeItemPurchasePrice', 'a present', 25, true);
  add('normalizeItemPurchasePrice', 'a present with a negative price', -10, true);
  add('normalizeItemPurchasePrice', 'a number string', '25', false);
  add('normalizeItemPurchasePrice', 'a boolean', true, false);
  add('normalizeItemPurchasePrice', 'null', null, false);

  for (const upkeep of [0, 120, 120.4, 120.5, 121.5, 0.5, 2.5, 1.4999999999999998]) {
    add('normalizeAnnualUpkeep', `the upkeep ${upkeep}`, upkeep);
  }
  add('normalizeAnnualUpkeep', 'the largest double below 0.5', 0.49999999999999994);
  add('normalizeAnnualUpkeep', 'a half above 2 ** 52', 4503599627370495.5);
  add('normalizeAnnualUpkeep', 'a huge upkeep', 1e21);
  for (const upkeep of [-0.4, -0.5, -1.5, -100]) {
    add('normalizeAnnualUpkeep', `the negative upkeep ${upkeep}`, upkeep);
  }
  add('normalizeAnnualUpkeep', 'a number string', '120');
  add('normalizeAnnualUpkeep', 'a boolean', true);
  add('normalizeAnnualUpkeep', 'null', null);
  add('normalizeAnnualUpkeep', 'an array', [120]);

  for (const frequency of frequencies) {
    add('normalizeAnnualUsageFrequency', `the option ${frequency}`, frequency);
  }
  // Around the 0.01 epsilon: in floating point, 7.01 and 182.64 are within it, and 0.26 is not.
  const nearOptions = [486.995, 182.62, 182.64, 30.435, 7.005, 6.99, 7.01, 7.02, 0.255, 0.26];
  for (const frequency of [...nearOptions, 0.009, -0.009, 20, 365, 1e9]) {
    add('normalizeAnnualUsageFrequency', `the value ${frequency}`, frequency);
  }
  add('normalizeAnnualUsageFrequency', 'a number string', '7');
  add('normalizeAnnualUsageFrequency', 'a boolean', true);
  add('normalizeAnnualUsageFrequency', 'null', null);

  add('normalizeUsageFrequencyInput', 'never', { mode: 'never' });
  add('normalizeUsageFrequencyInput', 'stable', { mode: 'stable' });
  add('normalizeUsageFrequencyInput', 'stable drops other keys', {
    mode: 'stable',
    months: [7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7],
  });
  add('normalizeUsageFrequencyInput', 'seasonal', seasonal([0, 0, 0, 0, 0, 7, 7, 7, 0, 0, 0, 0]));
  add(
    'normalizeUsageFrequencyInput',
    'seasonal zeroes invalid months',
    seasonal([7, -1, 'x', null, true, 1.5, 0, [7], { days: 7 }, 0, 14, 30.44]),
  );
  add('normalizeUsageFrequencyInput', 'seasonal with 11 months', seasonal(Array(11).fill(7)));
  add('normalizeUsageFrequencyInput', 'seasonal with 13 months', seasonal(Array(13).fill(7)));
  add('normalizeUsageFrequencyInput', 'seasonal without months', { mode: 'seasonal' });
  add('normalizeUsageFrequencyInput', 'seasonal with months as an object', {
    mode: 'seasonal',
    months: { 0: 7 },
  });
  add('normalizeUsageFrequencyInput', 'a mode in another case', { mode: 'Stable' });
  add('normalizeUsageFrequencyInput', 'no mode', {});
  add('normalizeUsageFrequencyInput', 'an array', [{ mode: 'stable' }]);
  add('normalizeUsageFrequencyInput', 'a mode string', 'stable');
  add('normalizeUsageFrequencyInput', 'null', null);
  add('normalizeUsageFrequencyInput', 'zero', 0);
  add('normalizeUsageFrequencyInput', 'a boolean', true);

  add('normalizeStoredIn', 'an ID', CONTAINER_ID);
  add('normalizeStoredIn', 'an ID with surrounding whitespace', `  ${CONTAINER_ID}\n\t`);
  add('normalizeStoredIn', 'an empty string', '');
  add('normalizeStoredIn', 'only spaces', '   ');
  // JavaScript's trim() and Python's strip() disagree on these characters.
  add('normalizeStoredIn', 'U+00A0 and U+FEFF are trimmed', ` ${CONTAINER_ID}﻿`);
  add('normalizeStoredIn', 'U+3000 and U+2028 are trimmed', `　${CONTAINER_ID} `);
  add('normalizeStoredIn', 'U+0085 is kept', `\u0085${CONTAINER_ID}`);
  add('normalizeStoredIn', 'U+001C and U+001F are kept', `\u001c${CONTAINER_ID}\u001f`);
  add('normalizeStoredIn', 'U+200B is kept', `​${CONTAINER_ID}`);
  add('normalizeStoredIn', 'U+180E is kept', `᠎${CONTAINER_ID}`);
  add('normalizeStoredIn', 'null', null);
  add('normalizeStoredIn', 'a number', 5);
  add('normalizeStoredIn', 'a boolean', true);
  add('normalizeStoredIn', 'an array', [CONTAINER_ID]);

  add('normalizeIsContainer', 'true', true);
  add('normalizeIsContainer', 'false', false);
  add('normalizeIsContainer', 'the string true', 'true');
  add('normalizeIsContainer', 'the number 1', 1);
  add('normalizeIsContainer', 'null', null);

  add('normalizeItemVolumeEstimate', 'a complete estimate', baseVolume());
  for (const compressibility of compressibilities) {
    add(
      'normalizeItemVolumeEstimate',
      `the compressibility ${compressibility}`,
      withVolume({ compressibility }),
    );
  }
  add(
    'normalizeItemVolumeEstimate',
    'zero dimensions',
    withDimensions({ width: 0, height: 0, depth: 0 }),
  );
  add('normalizeItemVolumeEstimate', 'fractional dimensions', withDimensions({ width: 12.5 }));
  for (const confidence of [0, 1, 1.5, -0.1, '0.7', true, null]) {
    add(
      'normalizeItemVolumeEstimate',
      `the confidence ${JSON.stringify(confidence)}`,
      withVolume({ confidence }),
    );
  }
  add('normalizeItemVolumeEstimate', 'no confidence', withoutKeys(baseVolume(), 'confidence'));
  add('normalizeItemVolumeEstimate', 'a missing depth', {
    ...baseVolume(),
    dimensionsCm: withoutKeys(baseVolume().dimensionsCm, 'depth'),
  });
  add('normalizeItemVolumeEstimate', 'a negative width', withDimensions({ width: -1 }));
  add('normalizeItemVolumeEstimate', 'a height string', withDimensions({ height: '42' }));
  add('normalizeItemVolumeEstimate', 'a boolean depth', withDimensions({ depth: true }));
  add('normalizeItemVolumeEstimate', 'a null width', withDimensions({ width: null }));
  add(
    'normalizeItemVolumeEstimate',
    'a compressibility in another case',
    withVolume({ compressibility: 'High' }),
  );
  add(
    'normalizeItemVolumeEstimate',
    'no compressibility',
    withoutKeys(baseVolume(), 'compressibility'),
  );
  add('normalizeItemVolumeEstimate', 'null dimensions', withVolume({ dimensionsCm: null }));
  add('normalizeItemVolumeEstimate', 'no dimensions', withoutKeys(baseVolume(), 'dimensionsCm'));
  add(
    'normalizeItemVolumeEstimate',
    'dimensions as an array',
    withVolume({ dimensionsCm: [40, 42, 10] }),
  );
  add('normalizeItemVolumeEstimate', 'other keys are dropped', {
    ...baseVolume(),
    dimensionsCm: { ...baseVolume().dimensionsCm, unit: 'cm' },
    source: 'recognition',
  });
  add('normalizeItemVolumeEstimate', 'null', null);
  add('normalizeItemVolumeEstimate', 'an array', [baseVolume()]);
  add('normalizeItemVolumeEstimate', 'a string', 'large');

  const itemWithoutDetected = () => withoutKeys(baseItem(), 'detected');
  add('createDetectedSnapshot', 'a complete item', itemWithoutDetected());
  add('createDetectedSnapshot', 'the orientation is normalized', {
    ...itemWithoutDetected(),
    orientation: 'sideways',
  });
  add(
    'createDetectedSnapshot',
    'a missing orientation becomes neutral',
    withoutKeys(itemWithoutDetected(), 'orientation'),
  );
  add('createDetectedSnapshot', 'the other fields are copied as they are', {
    ...itemWithoutDetected(),
    category: 'gadgets',
    size: 'XXL',
    weight: '0.3',
    color: null,
  });
  add(
    'createDetectedSnapshot',
    'a missing longDescription stays missing',
    withoutKeys(itemWithoutDetected(), 'longDescription'),
  );

  const itemCase = (name, item) => add('normalizeItem', name, item);
  itemCase('a complete item is unchanged', baseItem());
  itemCase('a present gets a zero price', withItem({ isPresent: true }));
  itemCase('isPresent is true only for the boolean true', withItem({ isPresent: 'true' }));
  itemCase('a negative price becomes zero', withItem({ purchasePrice: -10 }));
  itemCase('a fractional price is kept', withItem({ purchasePrice: 19.99 }));
  itemCase('annualUpkeep is rounded', withItem({ annualUpkeep: 12.5 }));
  itemCase('a negative annualUpkeep becomes zero', withItem({ annualUpkeep: -30 }));
  itemCase(
    'annualUsageFrequency snaps to a close option',
    withItem({ annualUsageFrequency: 30.435 }),
  );
  itemCase(
    'annualUsageFrequency far from every option becomes never',
    withItem({ annualUsageFrequency: 20 }),
  );
  itemCase(
    'seasonal usage zeroes invalid months',
    withItem({ usageFrequencyInput: seasonal([7, 7, -1, 'x', null, true, 1.5, 0, 0, 0, 14, 14]) }),
  );
  itemCase('storedIn is trimmed', withItem({ storedIn: `  ${CONTAINER_ID}\n` }));
  itemCase('storedIn equal to the item ID is cleared', withItem({ storedIn: ITEM_ID }));
  itemCase(
    'storedIn equal to the item ID after trimming is cleared',
    withItem({ storedIn: ` ${ITEM_ID} ` }),
  );
  itemCase('storedIn that is not a string becomes empty', withItem({ storedIn: null }));
  itemCase(
    'a missing lastEditedTime falls back to creationTime',
    withoutKeys(baseItem(), 'lastEditedTime'),
  );
  itemCase(
    'a lastEditedTime string falls back to creationTime',
    withItem({ lastEditedTime: String(LAST_EDITED_TIME) }),
  );
  itemCase(
    'a boolean lastEditedTime falls back to creationTime',
    withItem({ lastEditedTime: true }),
  );
  itemCase(
    'without both times, lastEditedTime falls back to now',
    withoutKeys(baseItem(), 'creationTime', 'lastEditedTime'),
  );
  itemCase(
    'a null creationTime is kept, and lastEditedTime falls back to now',
    withItem({ creationTime: null, lastEditedTime: null }),
  );
  itemCase('the legacy isDead field is removed', withItem({ isDead: true }));
  itemCase('isDead false is removed too', withItem({ isDead: false }));
  itemCase(
    'unknown enum values fall back',
    withItem({ category: 'gadgets', orientation: 'sideways', purchaseDateInput: 'someday' }),
  );
  itemCase(
    'a missing purchaseDateInput becomes date',
    withoutKeys(baseItem(), 'purchaseDateInput'),
  );
  itemCase(
    'an unknown purchase date passes through',
    withItem({ purchaseDate: -1, purchaseDateInput: 'unknown' }),
  );
  itemCase('size is not normalized', withItem({ size: 'XXL' }));
  itemCase(
    'number strings become zero',
    withItem({ purchasePrice: '25', annualUpkeep: '12', annualUsageFrequency: '7', weight: '0.3' }),
  );
  itemCase(
    'booleans are not numbers',
    withItem({ purchasePrice: true, annualUpkeep: true, annualUsageFrequency: true, weight: true }),
  );
  itemCase('weight keeps any number', withItem({ weight: -1 }));
  itemCase(
    'an incomplete volume estimate becomes the default',
    withItem({ volumeEstimate: withDimensions({ depth: null }) }),
  );
  itemCase('isContainer true is kept', withItem({ isContainer: true }));
  itemCase('isContainer is true only for the boolean true', withItem({ isContainer: 'yes' }));
  itemCase(
    'detected is copied without normalization',
    withItem({
      detected: { ...detectedSnapshot(), category: 'gadgets', orientation: 'sideways' },
    }),
  );
  itemCase(
    'other keys pass through',
    withItem({ thumbnail: 'data:image/jpeg;base64,AAAA', note: 'kept' }),
  );
  itemCase('a minimal item gets every default', { id: ITEM_ID, detected: { tags: [] } });

  return cases;
};

const roundTrip = (value) => JSON.parse(JSON.stringify(value));

// Throws on anything JSON cannot hold, such as undefined or NaN, so a case never records an
// input that differs from what the normalizer saw.
const assertJsonValue = (value, label) => {
  if (value === null || typeof value === 'string' || typeof value === 'boolean') return;
  if (typeof value === 'number' && Number.isFinite(value)) return;
  if (Array.isArray(value)) {
    for (const entry of value) assertJsonValue(entry, label);
    return;
  }
  if (typeof value === 'object' && Object.getPrototypeOf(value) === Object.prototype) {
    for (const entry of Object.values(value)) assertJsonValue(entry, label);
    return;
  }
  throw new Error(`${label}: ${String(value)} is not a JSON value.`);
};

const runCases = (functions, cases) => {
  const labels = new Set();
  return cases.map(({ function: functionName, name, args }) => {
    const label = `${functionName}: ${name}`;
    if (labels.has(label)) throw new Error(`Duplicate case: ${label}`);
    labels.add(label);
    const normalize = functions[functionName];
    if (!normalize) throw new Error(`Unknown function: ${label}`);
    assertJsonValue(args, label);

    const input = roundTrip(args);
    const result = normalize(...input);
    if (JSON.stringify(input) !== JSON.stringify(args)) {
      throw new Error(`${label} changed its input.`);
    }
    return { function: functionName, name, args, expected: roundTrip(result) };
  });
};

// Like JSON.stringify(value, null, 2), but an array or object that fits in 80 characters stays
// on one line, which keeps the fixtures easy to scan.
const formatJson = (value, indent = '') => {
  const compact = JSON.stringify(value);
  if (typeof value !== 'object' || value === null || compact.length <= 80) return compact;
  const inner = `${indent}  `;
  const lines = Array.isArray(value)
    ? value.map((entry) => inner + formatJson(entry, inner))
    : Object.entries(value).map(
        ([key, entry]) => `${inner}${JSON.stringify(key)}: ${formatJson(entry, inner)}`,
      );
  const [open, close] = Array.isArray(value) ? ['[', ']'] : ['{', '}'];
  return `${open}\n${lines.join(',\n')}\n${indent}${close}`;
};

// Escapes every character outside printable ASCII, so invisible ones such as U+FEFF show up in
// the fixtures. JSON syntax is ASCII, so this changes only how strings are spelled.
const escapeNonAscii = (text) =>
  text.replace(/[^\n -~]/g, (char) => `\\u${char.charCodeAt(0).toString(16).padStart(4, '0')}`);

const main = async () => {
  const server = await createServer({
    root: FRONTEND_DIR,
    logLevel: 'error',
    appType: 'custom',
    server: { middlewareMode: true, hmr: false, ws: false },
  });
  const realDateNow = Date.now;

  try {
    const load = (modulePath) => server.ssrLoadModule(modulePath);
    const itemStore = await load('/src/itemStore.ts');
    const itemCategory = await load('/src/itemCategory.ts');
    const itemOrientation = await load('/src/itemOrientation.ts');
    const itemPurchaseDate = await load('/src/itemPurchaseDate.ts');
    const itemPresent = await load('/src/itemPresent.ts');
    const itemCostUtils = await load('/src/utils/itemCostUtils.ts');
    const annualUsageFrequency = await load('/src/annualUsageFrequency.ts');
    const usageFrequencyInput = await load('/src/usageFrequencyInput.ts');
    const itemStorageLocation = await load('/src/itemStorageLocation.ts');
    const itemVolumeEstimate = await load('/src/itemVolumeEstimate.ts');

    const functions = {
      normalizeItemCategory: itemCategory.normalizeItemCategory,
      normalizeItemOrientation: itemOrientation.normalizeItemOrientation,
      normalizePurchaseDateInput: itemPurchaseDate.normalizePurchaseDateInput,
      normalizeItemIsPresent: itemPresent.normalizeItemIsPresent,
      normalizeItemPurchasePrice: itemPresent.normalizeItemPurchasePrice,
      normalizeAnnualUpkeep: itemCostUtils.normalizeAnnualUpkeep,
      normalizeAnnualUsageFrequency: annualUsageFrequency.normalizeAnnualUsageFrequency,
      normalizeUsageFrequencyInput: usageFrequencyInput.normalizeUsageFrequencyInput,
      normalizeStoredIn: itemStorageLocation.normalizeStoredIn,
      normalizeIsContainer: itemStorageLocation.normalizeIsContainer,
      normalizeItemVolumeEstimate: itemVolumeEstimate.normalizeItemVolumeEstimate,
      createDetectedSnapshot: itemStore.createDetectedSnapshot,
      normalizeItem: itemStore.normalizeItemForRead,
    };
    const cases = buildCases({
      categories: itemCategory.ITEM_CATEGORIES.map(({ key }) => key),
      orientations: itemOrientation.ITEM_ORIENTATIONS,
      frequencies: annualUsageFrequency.ANNUAL_USAGE_FREQUENCY_OPTIONS.map(({ value }) => value),
      compressibilities: itemVolumeEstimate.VOLUME_COMPRESSIBILITY_OPTIONS.map(
        ({ value }) => value,
      ),
    });

    Date.now = () => NOW;
    const results = runCases(functions, cases);
    Date.now = realDateNow;

    const fixture = { now: NOW, cases: results };
    await writeFile(OUTPUT_FILE, `${escapeNonAscii(formatJson(fixture))}\n`, 'utf8');
    console.log(`Wrote ${results.length} cases to ${path.relative(process.cwd(), OUTPUT_FILE)}.`);
  } finally {
    Date.now = realDateNow;
    await server.close();
  }
};

await main();
