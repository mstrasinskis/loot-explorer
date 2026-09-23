import { expect, type Page } from '@playwright/test';

export const setSliderIndexByTestId = async (
  page: Page,
  testId: string,
  index: number,
  optionCount: number,
): Promise<void> => {
  const slider = page.getByTestId(testId);
  await expect(slider).toBeVisible();

  const maxIndex = Math.max(0, optionCount - 1);
  const clampedIndex = Math.min(maxIndex, Math.max(0, index));
  const sliderThumb = slider.getByRole('slider');
  await expect(sliderThumb).toBeVisible();
  await sliderThumb.focus();
  await sliderThumb.press('Home');

  for (let stepIndex = 0; stepIndex < clampedIndex; stepIndex += 1) {
    await sliderThumb.press('ArrowRight');
  }

  await expect(sliderThumb).toHaveAttribute('aria-valuenow', String(clampedIndex));
};
