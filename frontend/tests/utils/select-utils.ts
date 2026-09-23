import { expect, type Page } from '@playwright/test';

const escapeAttributeValue = (value: string): string =>
  value.replace(/\\/g, '\\\\').replace(/"/g, '\\"');

export const selectOptionByTestId = async (
  page: Page,
  testId: string,
  value: string,
): Promise<void> => {
  const trigger = page.getByTestId(testId);
  await trigger.click();
  await page.locator(`[role="option"][data-option-value="${escapeAttributeValue(value)}"]`).click();
  await expect(trigger).toHaveAttribute('data-selected-value', value);
};

export const expectSelectValue = async (
  page: Page,
  testId: string,
  value: string,
): Promise<void> => {
  await expect(page.getByTestId(testId)).toHaveAttribute('data-selected-value', value);
};
