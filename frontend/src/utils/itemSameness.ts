import type { Item } from '../itemTypes';
import { ITEM_SIZES, type ItemSize } from '../itemSize';

// ─── Types ────────────────────────────────────────────────────────────────────

type Similarity = number | null;

type ItemSamenessRule =
  | { weight: number; kind: 'dice-text' }
  | { weight: number; kind: 'jaccard-set' }
  | { weight: number; kind: 'ordered-size' }
  | { weight: number; kind: 'exact' }
  | { weight: number; kind: 'number-relative' };

type ItemSamenessField = 'name' | 'tags' | 'description' | 'size' | 'material' | 'color' | 'weight';

// ─── Rules ────────────────────────────────────────────────────────────────────

export const ITEM_SAMENESS_RULES: Record<ItemSamenessField, ItemSamenessRule> = {
  tags: { weight: 0.15, kind: 'jaccard-set' },
  name: { weight: 0.45, kind: 'dice-text' },
  material: { weight: 0.15, kind: 'exact' },
  size: { weight: 0.1, kind: 'ordered-size' },
  weight: { weight: 0.1, kind: 'number-relative' },
  description: { weight: 0.05, kind: 'dice-text' },
  color: { weight: 0, kind: 'exact' },
};

// ─── Text helpers ─────────────────────────────────────────────────────────────

const normalizeText = (value: unknown): string => {
  if (typeof value !== 'string') return '';
  return value.trim().toLowerCase().replace(/\s+/g, ' ');
};

const tokenizeText = (value: unknown): Set<string> => {
  const text = normalizeText(value);
  if (text === '') return new Set();
  return new Set(text.split(/[^\p{L}\p{N}]+/u).filter(Boolean));
};

const normalizeTagSet = (value: unknown): ReadonlySet<string> => {
  if (!Array.isArray(value)) return new Set();
  return new Set(
    value
      .flatMap((tag) => (typeof tag === 'string' ? tag.split(',') : []))
      .map(normalizeText)
      .filter(Boolean),
  );
};

// ─── Set helpers ──────────────────────────────────────────────────────────────

const countSetOverlap = (a: ReadonlySet<string>, b: ReadonlySet<string>): number => {
  let count = 0;
  for (const v of a) if (b.has(v)) count++;
  return count;
};

// ─── Similarity strategies ────────────────────────────────────────────────────

const clamp01 = (value: number): number => Math.max(0, Math.min(1, value));

/** Sørensen–Dice coefficient on word tokens. */
const getDiceTextSimilarity = (left: unknown, right: unknown): Similarity => {
  const a = tokenizeText(left);
  const b = tokenizeText(right);
  if (a.size === 0 && b.size === 0) return null;
  if (a.size === 0 || b.size === 0) return 0;
  return clamp01((2 * countSetOverlap(a, b)) / (a.size + b.size));
};

/** Jaccard index on tag sets. */
const getJaccardSetSimilarity = (left: unknown, right: unknown): Similarity => {
  const a = normalizeTagSet(left);
  const b = normalizeTagSet(right);
  if (a.size === 0 && b.size === 0) return null;
  const overlap = countSetOverlap(a, b);
  const union = a.size + b.size - overlap;
  return union === 0 ? null : clamp01(overlap / union);
};

/** 1 if identical, 0 if different, null if both empty. */
const getExactSimilarity = (left: unknown, right: unknown): Similarity => {
  const a = normalizeText(left);
  const b = normalizeText(right);
  if (a === '' && b === '') return null;
  return a !== '' && a === b ? 1 : 0;
};

const SIZE_ORDER = new Map<ItemSize, number>(ITEM_SIZES.map((s, i) => [s, i]));
const MAX_SIZE_DISTANCE = ITEM_SIZES.length - 1;

/** Linear similarity based on ordinal distance between sizes. */
const getOrderedSizeSimilarity = (left: unknown, right: unknown): Similarity => {
  if (typeof left !== 'string' && typeof right !== 'string') return null;
  const a = SIZE_ORDER.get((typeof left === 'string' ? left.toUpperCase() : '') as ItemSize);
  const b = SIZE_ORDER.get((typeof right === 'string' ? right.toUpperCase() : '') as ItemSize);
  if (a === undefined && b === undefined) return null;
  if (a === undefined || b === undefined) return 0;
  return clamp01(1 - Math.abs(a - b) / MAX_SIZE_DISTANCE);
};

const toFiniteNumber = (value: unknown): number | null =>
  typeof value === 'number' && Number.isFinite(value) ? value : null;

/** Similarity based on ratio of difference to magnitude. */
const getRelativeNumberSimilarity = (left: unknown, right: unknown): Similarity => {
  const a = toFiniteNumber(left);
  const b = toFiniteNumber(right);
  if (a === null && b === null) return null;
  if (a === null || b === null) return 0;
  const magnitude = Math.max(Math.abs(a), Math.abs(b), 1);
  return clamp01(1 - Math.abs(a - b) / magnitude);
};

// ─── Field dispatch ───────────────────────────────────────────────────────────

const STRATEGY_BY_KIND: Record<ItemSamenessRule['kind'], (l: unknown, r: unknown) => Similarity> = {
  'dice-text': getDiceTextSimilarity,
  'jaccard-set': getJaccardSetSimilarity,
  'ordered-size': getOrderedSizeSimilarity,
  exact: getExactSimilarity,
  'number-relative': getRelativeNumberSimilarity,
};

// ─── Public API ───────────────────────────────────────────────────────────────

export const calculateItemSameness = (left: Item, right: Item): number => {
  let weightedScore = 0;
  let usedWeight = 0;

  for (const [field, rule] of Object.entries(ITEM_SAMENESS_RULES) as [
    ItemSamenessField,
    ItemSamenessRule,
  ][]) {
    const similarity = STRATEGY_BY_KIND[rule.kind](left[field], right[field]);
    if (similarity === null) continue;
    weightedScore += similarity * rule.weight;
    usedWeight += rule.weight;
  }

  return usedWeight === 0 ? 0 : clamp01(weightedScore / usedWeight);
};

/**
 * Finds up to `maxGroups` similar item groups by repeatedly running
 * `findSimilarItemGroup` on the items not yet assigned to a group.
 * Each group contains at least 2 items.
 */
export const findSimilarItemGroups = (
  items: Item[],
  threshold: number,
  maxGroups = 5,
  maxGroupSize = 10,
  maxItems = Infinity,
): Item[][] => {
  const groups: Item[][] = [];
  let remaining = [...items];
  let foundCount = 0;

  while (remaining.length >= 2 && groups.length < maxGroups) {
    if (foundCount >= maxItems - 2) break;
    const group = findSimilarItemGroup(remaining, threshold, maxGroupSize);
    if (group.length < 2) break;
    groups.push(group);
    foundCount += group.length;
    const groupIds = new Set(group.map((item) => item.id));
    remaining = remaining.filter((item) => !groupIds.has(item.id));
  }

  return groups;
};

/**
 * Finds a group of similar items using greedy cluster expansion:
 * 1. Seeds the group with the globally most-similar pair.
 * 2. Repeatedly adds the candidate most similar to any current group member,
 *    stopping when the best available similarity drops below `threshold`.
 * 3. Caps the group at `maxSize` items.
 */
export const findSimilarItemGroup = (items: Item[], threshold: number, maxSize = 10): Item[] => {
  if (items.length < 2) return [];

  // Find the most similar pair to seed the group
  let bestPairScore = -1;
  let seedA = items[0];
  let seedB = items[1];

  for (let i = 0; i < items.length; i++) {
    for (let j = i + 1; j < items.length; j++) {
      const score = calculateItemSameness(items[i], items[j]);
      if (score > bestPairScore) {
        bestPairScore = score;
        seedA = items[i];
        seedB = items[j];
      }
    }
  }

  const group: Item[] = [seedA, seedB];
  const remaining = items.filter((item) => item.id !== seedA.id && item.id !== seedB.id);

  // Expand: at each step add the candidate most similar to any group member
  while (group.length < maxSize && remaining.length > 0) {
    let bestScore = -1;
    let bestIndex = -1;

    for (let i = 0; i < remaining.length; i++) {
      const maxSim = group.reduce(
        (max, member) => Math.max(max, calculateItemSameness(remaining[i], member)),
        0,
      );
      if (maxSim > bestScore) {
        bestScore = maxSim;
        bestIndex = i;
      }
    }

    if (bestScore < threshold || bestIndex === -1) break;

    group.push(remaining[bestIndex]);
    remaining.splice(bestIndex, 1);
  }

  return group;
};
