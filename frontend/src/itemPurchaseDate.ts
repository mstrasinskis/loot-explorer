export type PurchaseDateInput = 'unknown' | 'date' | 'owned-for';

export const UNKNOWN_PURCHASE_DATE_VALUE = -1;

export type OwnedForPreset =
  | '0'
  | '1w'
  | '1m'
  | '2m'
  | '6m'
  | '1y'
  | '2y'
  | '5y'
  | '10y'
  | '15y'
  | '25+y';

type OwnedForPresetDefinition = {
  value: OwnedForPreset;
  buttonLabel: string;
  friendlyLabel: string;
  getTimestamp: (now: Date) => number;
};

const shiftDate = (baseDate: Date, updater: (date: Date) => void): number => {
  const shiftedDate = new Date(baseDate);
  updater(shiftedDate);
  return shiftedDate.getTime();
};

export const DEFAULT_PURCHASE_DATE_INPUT: PurchaseDateInput = 'unknown';
export const LEGACY_PURCHASE_DATE_INPUT: PurchaseDateInput = 'date';
export const DEFAULT_OWNED_FOR_PRESET: OwnedForPreset = '0';

export const OWNED_FOR_PRESET_DEFINITIONS: ReadonlyArray<OwnedForPresetDefinition> = [
  {
    value: '0',
    buttonLabel: 'New',
    friendlyLabel: 'Brand New',
    getTimestamp: (now) => now.getTime(),
  },
  {
    value: '1w',
    buttonLabel: '1w',
    friendlyLabel: 'A week or so',
    getTimestamp: (now) => shiftDate(now, (date) => date.setDate(date.getDate() - 7)),
  },
  {
    value: '1m',
    buttonLabel: '1m',
    friendlyLabel: 'A month or so',
    getTimestamp: (now) => shiftDate(now, (date) => date.setMonth(date.getMonth() - 1)),
  },
  {
    value: '2m',
    buttonLabel: '2m',
    friendlyLabel: 'A few months',
    getTimestamp: (now) => shiftDate(now, (date) => date.setMonth(date.getMonth() - 2)),
  },
  {
    value: '6m',
    buttonLabel: '6m',
    friendlyLabel: 'Roughly 6 months',
    getTimestamp: (now) => shiftDate(now, (date) => date.setMonth(date.getMonth() - 6)),
  },
  {
    value: '1y',
    buttonLabel: '1y',
    friendlyLabel: 'About a year',
    getTimestamp: (now) => shiftDate(now, (date) => date.setFullYear(date.getFullYear() - 1)),
  },
  {
    value: '2y',
    buttonLabel: '2y',
    friendlyLabel: 'A couple of years',
    getTimestamp: (now) => shiftDate(now, (date) => date.setFullYear(date.getFullYear() - 2)),
  },
  {
    value: '5y',
    buttonLabel: '5y',
    friendlyLabel: 'Around 5 years',
    getTimestamp: (now) => shiftDate(now, (date) => date.setFullYear(date.getFullYear() - 5)),
  },
  {
    value: '10y',
    buttonLabel: '10y',
    friendlyLabel: 'Roughly 10 years',
    getTimestamp: (now) => shiftDate(now, (date) => date.setFullYear(date.getFullYear() - 10)),
  },
  {
    value: '15y',
    buttonLabel: '15y',
    friendlyLabel: '15 years or so',
    getTimestamp: (now) => shiftDate(now, (date) => date.setFullYear(date.getFullYear() - 15)),
  },
  {
    value: '25+y',
    buttonLabel: '25+y',
    friendlyLabel: '25+ years (Vintage)',
    getTimestamp: (now) => shiftDate(now, (date) => date.setFullYear(date.getFullYear() - 25)),
  },
] as const;

const OWNED_FOR_PRESET_DEFINITION_BY_VALUE = new Map(
  OWNED_FOR_PRESET_DEFINITIONS.map((definition) => [definition.value, definition]),
);

export const normalizePurchaseDateInput = (
  value: unknown,
  fallback: PurchaseDateInput = LEGACY_PURCHASE_DATE_INPUT,
): PurchaseDateInput => {
  if (value === 'unknown' || value === 'owned-for' || value === 'date') {
    return value;
  }

  return fallback;
};

const normalizeNow = (now: number | Date): Date => {
  if (now instanceof Date) {
    return new Date(now.getTime());
  }

  return new Date(now);
};

export const getOwnedForPresetFriendlyLabel = (preset: OwnedForPreset): string =>
  OWNED_FOR_PRESET_DEFINITION_BY_VALUE.get(preset)?.friendlyLabel ??
  OWNED_FOR_PRESET_DEFINITION_BY_VALUE.get(DEFAULT_OWNED_FOR_PRESET)?.friendlyLabel ??
  'Brand New';

export const getPurchaseDateTimestampForOwnedForPreset = (
  preset: OwnedForPreset,
  now: number | Date = Date.now(),
): number => {
  const normalizedNow = normalizeNow(now);
  const definition = OWNED_FOR_PRESET_DEFINITION_BY_VALUE.get(preset);

  if (!definition) {
    return (
      OWNED_FOR_PRESET_DEFINITION_BY_VALUE.get(DEFAULT_OWNED_FOR_PRESET)?.getTimestamp(
        normalizedNow,
      ) ?? normalizedNow.getTime()
    );
  }

  return definition.getTimestamp(normalizedNow);
};

export const getOwnedForPresetForPurchaseDate = (
  purchaseDate: number,
  now: number | Date = Date.now(),
): OwnedForPreset => {
  const normalizedNow = normalizeNow(now);
  const matchingDefinition = OWNED_FOR_PRESET_DEFINITION_BY_VALUE.get('25+y');

  if (matchingDefinition && purchaseDate <= matchingDefinition.getTimestamp(normalizedNow)) {
    return matchingDefinition.value;
  }

  let closestPreset: OwnedForPreset = DEFAULT_OWNED_FOR_PRESET;
  let closestDistance = Number.POSITIVE_INFINITY;

  for (const definition of OWNED_FOR_PRESET_DEFINITIONS) {
    const distance = Math.abs(definition.getTimestamp(normalizedNow) - purchaseDate);
    if (distance < closestDistance) {
      closestDistance = distance;
      closestPreset = definition.value;
    }
  }

  return closestPreset;
};
