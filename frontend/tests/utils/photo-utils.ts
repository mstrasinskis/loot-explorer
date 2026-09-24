import { expect, type Locator, type Page } from '@playwright/test';

const ROTATABLE_PHOTO_BUFFER = Buffer.from(
  `<svg xmlns="http://www.w3.org/2000/svg" width="60" height="30" viewBox="0 0 60 30">
    <rect width="60" height="30" fill="#123456" />
    <rect x="42" width="18" height="30" fill="#ffb703" />
  </svg>`,
);

export const uploadPhoto = async (
  page: Page,
  trigger: Locator,
  filePath: string,
): Promise<void> => {
  const [fileChooser] = await Promise.all([page.waitForEvent('filechooser'), trigger.click()]);

  await fileChooser.setFiles(filePath);
};

export const uploadRotatablePhoto = async (page: Page, trigger: Locator): Promise<void> => {
  const [fileChooser] = await Promise.all([page.waitForEvent('filechooser'), trigger.click()]);

  await fileChooser.setFiles({
    name: 'rotatable-photo.svg',
    mimeType: 'image/svg+xml',
    buffer: ROTATABLE_PHOTO_BUFFER,
  });
};

export const expectNaturalImageSize = async (
  image: Locator,
  expectedWidth: number,
  expectedHeight: number,
): Promise<void> => {
  await expect(image).toBeVisible();
  await expect
    .poll(async () => {
      return image.evaluate((element) => {
        const img = element as HTMLImageElement;
        return `${img.naturalWidth}x${img.naturalHeight}`;
      });
    })
    .toBe(`${expectedWidth}x${expectedHeight}`);
};
