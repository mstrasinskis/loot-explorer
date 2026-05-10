import { expect, test } from '@playwright/test';
import { DEFAULT_ANNUAL_USAGE_FREQUENCY } from '../src/annualUsageFrequency';
import type { Item } from '../src/db';
import { calculateItemSameness, ITEM_SAMENESS_RULES } from '../src/utils/itemSameness';

type ScoredField = keyof typeof ITEM_SAMENESS_RULES;

const createItem = (overrides: Partial<Item> = {}): Item => ({
  id: 'item-a',
  creationTime: 1,
  lastEditedTime: 1,
  name: 'Blue Cotton Shirt',
  owner: 'me',
  description: 'Lightweight travel layer',
  size: 'M',
  tags: ['travel', 'shirt'],
  color: 'blue',
  material: 'cotton',
  purchaseDate: 1_700_000_000_000,
  purchaseDateInput: 'date',
  purchasePrice: 80,
  annualUpkeep: 0,
  annualUsageFrequency: DEFAULT_ANNUAL_USAGE_FREQUENCY,
  usageHistory: [],
  storedIn: '',
  isContainer: false,
  isPresent: false,
  weight: 0.3,
  ...overrides,
});

const getExpectedWeightedScore = (
  similarities: Partial<Record<ScoredField, number | null>>,
): number => {
  let weightedScore = 0;
  let usedWeight = 0;

  for (const [field, similarity] of Object.entries(similarities) as [
    ScoredField,
    number | null,
  ][]) {
    if (similarity === null || similarity === undefined) {
      continue;
    }

    const weight = ITEM_SAMENESS_RULES[field].weight;
    weightedScore += similarity * weight;
    usedWeight += weight;
  }

  return usedWeight === 0 ? 0 : weightedScore / usedWeight;
};

test.describe('item sameness', () => {
  test('returns 1 when all scored fields match even if ignored fields differ', () => {
    const left = createItem();
    const right = createItem({
      id: 'item-b',
      creationTime: 99,
      owner: 'sam',
      purchaseDate: 1_900_000_000_000,
      purchasePrice: 0,
      isPresent: true,
    });

    expect(calculateItemSameness(left, right)).toBe(1);
  });

  test('normalizes case, punctuation, whitespace, and duplicate tags before comparing', () => {
    const left = createItem({
      name: 'Blue Cotton Shirt',
      description: 'Lightweight travel layer',
      tags: ['travel', 'shirt'],
      color: 'blue',
      material: 'cotton',
    });
    const right = createItem({
      name: '  blue cotton-shirt  ',
      description: 'Lightweight, travel layer!',
      tags: ['Travel', 'shirt', 'travel'],
      color: ' BLUE ',
      material: ' Cotton ',
    });

    expect(calculateItemSameness(left, right)).toBe(1);
  });

  test('uses Dice similarity for names', () => {
    const left = createItem({
      name: 'Blue Cotton Shirt',
      description: '',
      tags: [],
      weight: undefined,
    });
    const right = createItem({
      name: 'Blue Shirt',
      description: '',
      tags: [],
      weight: undefined,
    });

    const expectedNameSimilarity = 0.8;
    const usedWeight =
      ITEM_SAMENESS_RULES.name.weight +
      ITEM_SAMENESS_RULES.size.weight +
      ITEM_SAMENESS_RULES.material.weight +
      ITEM_SAMENESS_RULES.color.weight;
    const expectedScore =
      (expectedNameSimilarity * ITEM_SAMENESS_RULES.name.weight +
        ITEM_SAMENESS_RULES.size.weight +
        ITEM_SAMENESS_RULES.material.weight +
        ITEM_SAMENESS_RULES.color.weight) /
      usedWeight;

    expect(calculateItemSameness(left, right)).toBeCloseTo(expectedScore, 8);
  });

  test('uses Jaccard similarity for tags', () => {
    const left = createItem({
      tags: ['travel', 'shirt'],
    });
    const right = createItem({
      tags: ['travel', 'summer'],
    });

    const expectedScore = getExpectedWeightedScore({
      name: 1,
      tags: 1 / 3,
      description: 1,
      size: 1,
      material: 1,
      color: 1,
      weight: 1,
    });

    expect(calculateItemSameness(left, right)).toBeCloseTo(expectedScore, 8);
  });

  test('splits comma-separated tag entries before comparing tags', () => {
    const left = createItem({
      tags: ['travel, shirt'],
    });
    const right = createItem({
      tags: ['travel', 'shirt'],
    });

    expect(calculateItemSameness(left, right)).toBe(1);
  });

  test('uses Dice similarity for descriptions', () => {
    const left = createItem({
      description: 'Lightweight travel layer',
      tags: [],
      weight: undefined,
    });
    const right = createItem({
      description: 'Lightweight layer',
      tags: [],
      weight: undefined,
    });

    const expectedDescriptionSimilarity = 0.8;
    const usedWeight =
      ITEM_SAMENESS_RULES.name.weight +
      ITEM_SAMENESS_RULES.description.weight +
      ITEM_SAMENESS_RULES.size.weight +
      ITEM_SAMENESS_RULES.material.weight +
      ITEM_SAMENESS_RULES.color.weight;
    const expectedScore =
      (ITEM_SAMENESS_RULES.name.weight +
        expectedDescriptionSimilarity * ITEM_SAMENESS_RULES.description.weight +
        ITEM_SAMENESS_RULES.size.weight +
        ITEM_SAMENESS_RULES.material.weight +
        ITEM_SAMENESS_RULES.color.weight) /
      usedWeight;

    expect(calculateItemSameness(left, right)).toBeCloseTo(expectedScore, 8);
  });

  test('gives half credit when sizes are adjacent', () => {
    const left = createItem({
      size: 'M',
    });
    const right = createItem({
      size: 'L',
    });

    const expectedScore = getExpectedWeightedScore({
      name: 1,
      tags: 1,
      description: 1,
      size: 0.5,
      material: 1,
      color: 1,
      weight: 1,
    });

    expect(calculateItemSameness(left, right)).toBeCloseTo(expectedScore, 8);
  });

  test('ignores optional weight when it is missing on both items', () => {
    const left = createItem({
      weight: undefined,
    });
    const right = createItem({
      weight: undefined,
    });

    expect(calculateItemSameness(left, right)).toBe(1);
  });

  test('treats one-sided missing weight as no match for that field', () => {
    const left = createItem({
      weight: undefined,
    });
    const right = createItem({
      weight: 0.3,
    });

    const expectedScore = getExpectedWeightedScore({
      name: 1,
      tags: 1,
      description: 1,
      size: 1,
      material: 1,
      color: 1,
      weight: 0,
    });

    expect(calculateItemSameness(left, right)).toBeCloseTo(expectedScore, 8);
  });

  test('scores weight proportionally when both items have it', () => {
    const left = createItem({
      weight: 1,
    });
    const right = createItem({
      weight: 2,
    });

    const expectedScore = getExpectedWeightedScore({
      name: 1,
      tags: 1,
      description: 1,
      size: 1,
      material: 1,
      color: 1,
      weight: 0.5,
    });

    expect(calculateItemSameness(left, right)).toBeCloseTo(expectedScore, 8);
  });

  test('returns 0 for completely different scored fields', () => {
    const left = createItem({
      name: 'Blue Cotton Shirt',
      description: 'Lightweight travel layer',
      tags: ['travel', 'shirt'],
      size: 'S',
      material: 'cotton',
      color: 'blue',
      weight: undefined,
    });
    const right = createItem({
      name: 'Cast Iron Pot',
      description: 'Heavy kitchen cookware',
      tags: ['kitchen', 'cooking'],
      size: 'XL',
      material: 'metal',
      color: 'black',
      weight: 8,
    });

    expect(calculateItemSameness(left, right)).toBe(0);
  });
});
