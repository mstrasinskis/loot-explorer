import type { Locator, Page } from '@playwright/test';

export const uploadPhoto = async (
  page: Page,
  trigger: Locator,
  filePath: string,
): Promise<void> => {
  const [fileChooser] = await Promise.all([page.waitForEvent('filechooser'), trigger.click()]);

  await fileChooser.setFiles(filePath);
};
