import { expect, type Page } from '@playwright/test'

export const setSliderIndexByTestId = async (
  page: Page,
  testId: string,
  index: number,
  optionCount: number,
): Promise<void> => {
  const slider = page.getByTestId(testId)
  await expect(slider).toBeVisible()

  const box = await slider.boundingBox()
  if (!box) {
    throw new Error(`Could not resolve slider bounds for ${testId}`)
  }

  const maxIndex = Math.max(0, optionCount - 1)
  const clampedIndex = Math.min(maxIndex, Math.max(0, index))
  const ratio = maxIndex === 0 ? 0 : clampedIndex / maxIndex
  await page.mouse.click(box.x + box.width * ratio, box.y + box.height / 2)
}
