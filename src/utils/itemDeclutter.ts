import type { Item } from '../db';
import { calculateItemSameness } from './itemSameness';

const SIZE_RANK: Partial<Record<string, number>> = { XS: 0, S: 1, M: 2, L: 3, XL: 4 };
const MAX_SIZE_RANK = 4;

// AnnualUsageFrequency: 0.25 = many times a day (frequent), 487 = hardly ever (infrequent), 0 = never
const MIN_AUF = 0.25;
const MAX_AUF = 487;

const WEIGHTS = {
  usageFrequency: 0.3,
  sameness: 0.3,
  annualUpkeep: 0.12,
  purchaseDate: 0.1,
  creationTime: 0.08,
  weight: 0.06,
  size: 0.04,
} as const;

export type ScoredItem = { item: Item; score: number };

const normalize = (value: number, min: number, max: number): number =>
  max === min ? 0 : (value - min) / (max - min);

export const calculateDeclutterScores = (items: Item[]): ScoredItem[] => {
  if (items.length === 0) return [];

  const maxUpkeep = items.reduce((m, i) => Math.max(m, i.annualUpkeep ?? 0), 0);
  const minPurchaseDate = items.reduce((m, i) => Math.min(m, i.purchaseDate), Infinity);
  const maxPurchaseDate = items.reduce((m, i) => Math.max(m, i.purchaseDate), -Infinity);
  const minCreationTime = items.reduce((m, i) => Math.min(m, i.creationTime), Infinity);
  const maxCreationTime = items.reduce((m, i) => Math.max(m, i.creationTime), -Infinity);
  const maxWeight = items.reduce((m, i) => Math.max(m, i.weight ?? 0), 0);

  const maxSamenessByItemId = new Map<string, number>();
  for (let i = 0; i < items.length; i++) {
    let max = 0;
    for (let j = 0; j < items.length; j++) {
      if (i === j) continue;
      const s = calculateItemSameness(items[i], items[j]);
      if (s > max) max = s;
    }
    maxSamenessByItemId.set(items[i].id, max);
  }

  return items
    .map((item) => {
      // Never (0) = strongest declutter signal; otherwise normalize within the valid range
      const usageFrequencyScore =
        item.annualUsageFrequency === 0
          ? 1
          : normalize(Math.min(item.annualUsageFrequency, MAX_AUF), MIN_AUF, MAX_AUF);
      const upkeepScore = normalize(item.annualUpkeep ?? 0, 0, maxUpkeep);
      const samenessScore = maxSamenessByItemId.get(item.id) ?? 0;
      const purchaseDateScore = normalize(
        maxPurchaseDate - item.purchaseDate,
        0,
        maxPurchaseDate - minPurchaseDate,
      );
      const creationTimeScore = normalize(
        maxCreationTime - item.creationTime,
        0,
        maxCreationTime - minCreationTime,
      );
      const weightScore = normalize(item.weight ?? 0, 0, maxWeight);
      const sizeScore = (SIZE_RANK[item.size] ?? 2) / MAX_SIZE_RANK;

      const score =
        WEIGHTS.usageFrequency * usageFrequencyScore +
        WEIGHTS.annualUpkeep * upkeepScore +
        WEIGHTS.sameness * samenessScore +
        WEIGHTS.purchaseDate * purchaseDateScore +
        WEIGHTS.creationTime * creationTimeScore +
        WEIGHTS.weight * weightScore +
        WEIGHTS.size * sizeScore;

      return { item, score };
    })
    .sort((a, b) => b.score - a.score);
};
