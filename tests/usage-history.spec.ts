import { expect, test } from '@playwright/test';
import {
  calculateExpectedUsesFromUsageHistory,
  removeUsageHistoryEntryAt,
  validateUsageHistory,
  type UsageHistoryEntry,
} from '../src/usageHistory';

const MILLISECONDS_IN_DAY = 24 * 60 * 60 * 1000;
const YEAR = 365.25 * MILLISECONDS_IN_DAY;

test.describe('usage history', () => {
  test('counts AUF during active windows and single-use entries while paused', () => {
    const usageHistory: UsageHistoryEntry[] = [
      [YEAR / 4, 'pause'],
      [YEAR / 3, 'single-use'],
      [YEAR / 2, 'single-use'],
      [YEAR * 0.75, 'resume'],
    ];

    const expectedUses = calculateExpectedUsesFromUsageHistory(0, 7, usageHistory, YEAR);

    const weeklyUsesPerYear = 365.25 / 7;
    const activeYears = 0.25 + 0.25;
    expect(expectedUses).toBeCloseTo(weeklyUsesPerYear * activeYears + 2, 8);
  });

  test('does not project AUF after an open pause', () => {
    const expectedUses = calculateExpectedUsesFromUsageHistory(0, 7, [[YEAR / 2, 'pause']], YEAR);

    expect(expectedUses).toBeCloseTo((365.25 / 7) * 0.5, 8);
  });

  test('validates alternating pause and resume state', () => {
    expect(
      validateUsageHistory([
        [1, 'pause'],
        [2, 'single-use'],
        [3, 'resume'],
      ]).isValid,
    ).toBe(true);
    expect(
      validateUsageHistory([
        [1, 'pause'],
        [2, 'pause'],
      ]).isValid,
    ).toBe(false);
    expect(validateUsageHistory([[1, 'resume']]).isValid).toBe(false);
    expect(validateUsageHistory([[1, 'single-use']]).isValid).toBe(false);
    expect(
      validateUsageHistory([
        [1, 'pause'],
        [2, 'resume'],
        [3, 'single-use'],
      ]).isValid,
    ).toBe(false);
  });

  test('removing a pause removes entries through the next resume', () => {
    const usageHistory: UsageHistoryEntry[] = [
      [1, 'pause'],
      [2, 'single-use'],
      [3, 'resume'],
      [4, 'pause'],
    ];

    expect(removeUsageHistoryEntryAt(usageHistory, 0)).toEqual([[4, 'pause']]);
  });
});
