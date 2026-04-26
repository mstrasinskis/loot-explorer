import { expect, Page } from '@playwright/test';
import {
  ANNUAL_USAGE_FREQUENCY_OPTIONS,
  DEFAULT_ANNUAL_USAGE_FREQUENCY,
  getAnnualUsageFrequencyLabel,
  type AnnualUsageFrequency,
} from '../../src/annualUsageFrequency';
import { DEFAULT_ITEM_SIZE, getItemSizeDisplayName } from '../../src/itemSize';
import { OWNED_FOR_PRESET_DEFINITIONS, type OwnedForPreset, type PurchaseDateInput } from '../../src/itemPurchaseDate';

export type ItemInput = {
  name: string;
  owner?: string;
  description?: string;
  size?: string;
  tags: string;
  color: string;
  material: string;
  purchaseDate: string;
  purchaseDateInput?: PurchaseDateInput;
  ownedForPreset?: OwnedForPreset;
  purchasePrice: string;
  annualUpkeep?: string;
  annualUsageFrequency?: AnnualUsageFrequency;
  storedIn?: string;
  isContainer?: boolean;
  isPresent?: boolean;
  weight: string;
  expectedHomeViewMode?: 'standard' | 'compact';
};

const toTestIdPart = (value: string): string => (
  value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)/g, '')
);

const setOwnedForPreset = async (page: Page, testId: string, preset: OwnedForPreset): Promise<void> => {
  const presetIndex = OWNED_FOR_PRESET_DEFINITIONS.findIndex((presetDefinition) => presetDefinition.value === preset)
  if (presetIndex < 0) {
    throw new Error(`Unknown owned-for preset: ${preset}`)
  }

  await page.getByTestId(testId).evaluate((element, nextValue) => {
    const input = element as HTMLInputElement
    input.value = String(nextValue)
    input.dispatchEvent(new Event('input', { bubbles: true }))
    input.dispatchEvent(new Event('change', { bubbles: true }))
  }, presetIndex)
}

export const setAnnualUsageFrequency = async (
  page: Page,
  testId: string,
  annualUsageFrequency: AnnualUsageFrequency,
): Promise<void> => {
  const optionIndex = ANNUAL_USAGE_FREQUENCY_OPTIONS.findIndex((option) => option.value === annualUsageFrequency)
  if (optionIndex < 0) {
    throw new Error(`Unknown annual usage frequency: ${annualUsageFrequency}`)
  }

  await page.getByTestId(testId).evaluate((element, nextValue) => {
    const input = element as HTMLInputElement
    input.value = String(nextValue)
    input.dispatchEvent(new Event('input', { bubbles: true }))
    input.dispatchEvent(new Event('change', { bubbles: true }))
  }, optionIndex)
}

export const createItemManually = async (page: Page, item: ItemInput): Promise<string> => {
  const expectedHomeViewMode = item.expectedHomeViewMode ?? 'standard';
  const expectedAnnualUsageFrequencyLabel = getAnnualUsageFrequencyLabel(
    item.annualUsageFrequency ?? DEFAULT_ANNUAL_USAGE_FREQUENCY,
  );
  const owner = item.owner?.trim() ?? '';

  await page.goto('/');
  await page.getByTestId('home-add-menu-button').click();
  await page.getByTestId('add-manually-link').click();

  await expect(page).toHaveURL(/\/add-item$/);
  await page.getByTestId('item-name-input').fill(item.name);
  if (owner !== '' && owner.toLowerCase() !== 'me') {
    await page.getByTestId('item-owner-not-me-toggle').click();
    await page.getByTestId('item-owner-input').fill(owner);
  } else {
    await expect(page.getByTestId('item-owner-me-toggle')).toHaveAttribute('aria-pressed', 'true');
    await expect(page.getByTestId('item-owner-input')).toHaveCount(0);
  }
  await page.getByTestId('item-description-input').fill(item.description ?? '');
  await page.getByTestId('item-size-select').selectOption(item.size ?? DEFAULT_ITEM_SIZE);
  await page.getByTestId('item-tags-input').fill(item.tags);
  await page.getByTestId('item-material-select').selectOption(item.material);
  if (item.purchaseDateInput === 'owned-for') {
    const ownedForPreset = item.ownedForPreset ?? '0';
    await page.getByTestId('item-purchase-date-mode-owned-for').click();
    await setOwnedForPreset(page, 'item-purchase-date-owned-for-slider', ownedForPreset);
  } else {
    await page.getByTestId('item-purchase-date-mode-date').click();
    await page.getByTestId('item-purchase-date-input').fill(item.purchaseDate);
  }
  if (item.isPresent) {
    await page.getByTestId('item-present-toggle').click();
    await expect(page.getByTestId('item-present-label')).toHaveText('Present');
    await expect(page.getByTestId('item-price-input')).toHaveCount(0);
  } else {
    await page.getByTestId('item-price-input').fill(item.purchasePrice);
  }
  if (item.annualUpkeep !== undefined) {
    await page.getByTestId('item-annual-upkeep-input').fill(item.annualUpkeep);
  }
  await page.getByTestId('item-weight-input').fill(item.weight);
  await page.getByTestId('item-photo-tab').click();
  await page.getByTestId(`item-color-option-${toTestIdPart(item.color)}`).click();
  if (item.annualUsageFrequency !== undefined) {
    await page.getByTestId('item-usage-tab').click();
    await setAnnualUsageFrequency(page, 'item-annual-usage-frequency-slider', item.annualUsageFrequency);
  }
  if (item.storedIn !== undefined) {
    await page.getByTestId('item-storage-tab').click();
    await page.getByTestId('item-stored-in-select').selectOption(item.storedIn);
  }
  if (item.isContainer) {
    await page.getByTestId('item-storage-tab').click();
    await page.getByTestId('item-is-container-checkbox').check();
  }
  await page.getByTestId('save-item-button').click();

  await expect(page).toHaveURL('/');
  const createdItemName = page.getByTestId(/item-name-/).filter({ hasText: item.name });
  await expect(createdItemName).toHaveCount(1);

  const itemNameTestId = await createdItemName.first().getAttribute('data-test-id');
  const itemId = itemNameTestId?.replace('item-name-', '');
  if (!itemId) {
    throw new Error('Could not resolve created item id from home card.');
  }

  await expect(page.getByTestId(`item-color-${itemId}`)).toHaveAttribute('aria-label', item.color);
  await expect(page.getByTestId(`item-card-${itemId}`)).toBeVisible();
  if (item.isPresent) {
    await expect(page.getByTestId(`item-present-badge-${itemId}`)).toBeVisible();
  }
  if (item.isContainer) {
    await expect(page.getByTestId(`item-container-badge-${itemId}`)).toBeVisible();
  }

  if (expectedHomeViewMode === 'compact') {
    await expect(page.getByTestId('home-item-list')).toHaveAttribute('data-home-view-mode', 'compact');
    await expect(page.getByTestId(`item-size-${itemId}`)).toHaveCount(0);
    await expect(page.getByTestId(`item-price-${itemId}`)).toHaveCount(0);
    await expect(page.getByTestId(`item-weight-${itemId}`)).toHaveCount(0);
    await expect(page.getByTestId(`item-annual-usage-frequency-${itemId}`)).toHaveCount(0);
    return itemId;
  }

  await expect(page.getByTestId(`item-size-${itemId}`)).toHaveText(getItemSizeDisplayName(item.size ?? DEFAULT_ITEM_SIZE));
  if (item.isPresent) {
    await expect(page.getByTestId(`item-price-${itemId}`)).toHaveText('Present');
  } else {
    await expect(page.getByTestId(`item-price-${itemId}`)).toHaveText(`$${Number(item.purchasePrice).toFixed(2)}`);
  }
  await expect(page.getByTestId(`item-weight-${itemId}`)).toHaveText(`${Number(item.weight)} kg`);
  await expect(page.getByTestId(`item-annual-usage-frequency-${itemId}`)).toHaveText(expectedAnnualUsageFrequencyLabel);
  return itemId;
};
