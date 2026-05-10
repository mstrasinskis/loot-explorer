import type { Page } from '@playwright/test';
import {
  ANNUAL_USAGE_FREQUENCY_OPTIONS,
  type AnnualUsageFrequency,
} from '../../src/annualUsageFrequency';
import { setSliderIndexByTestId } from './slider-utils';

export const setAnnualUsageFrequency = async (
  page: Page,
  testId: string,
  annualUsageFrequency: AnnualUsageFrequency,
): Promise<void> => {
  const optionIndex = ANNUAL_USAGE_FREQUENCY_OPTIONS.findIndex(
    (option) => option.value === annualUsageFrequency,
  );
  if (optionIndex < 0) {
    throw new Error(`Unknown annual usage frequency: ${annualUsageFrequency}`);
  }

  await setSliderIndexByTestId(page, testId, optionIndex, ANNUAL_USAGE_FREQUENCY_OPTIONS.length);
};
