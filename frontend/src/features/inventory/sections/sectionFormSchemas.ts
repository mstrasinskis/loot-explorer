import { z } from 'zod';
import type { ItemCategory } from '../../../itemCategory';
import type { AnnualUsageFrequency } from '../../../annualUsageFrequency';
import type { UsageFrequencyInput } from '../../../usageFrequencyInput';
import type { PurchaseDateInput } from '../../../itemPurchaseDate';
import type { ItemColor } from '../../../itemColor';
import type { ItemOrientation } from '../../../itemOrientation';
import type { VolumeCompressibility } from '../../../itemVolumeEstimate';
import type { ItemMaterial } from '../itemFormSchema';

export const basicSectionSchema = z.object({
  name: z.string().min(1, 'Name is required'),
  description: z.string(),
  category: z.custom<ItemCategory>(),
});

export type BasicSectionFormValues = z.infer<typeof basicSectionSchema>;

export const costUsageSectionSchema = z.object({
  isPresent: z.boolean(),
  purchasePrice: z.string(),
  annualUpkeep: z.string(),
  annualUsageFrequency: z.custom<AnnualUsageFrequency>(),
  usageFrequencyInput: z.custom<UsageFrequencyInput>(),
  purchaseDate: z.string(),
  purchaseDateInput: z.custom<PurchaseDateInput>(),
});

export type CostUsageSectionFormValues = z.infer<typeof costUsageSectionSchema>;

export const physicalSectionSchema = z.object({
  weight: z.string(),
  color: z.custom<ItemColor>(),
  material: z.custom<ItemMaterial>(),
  dimensionWidth: z.string(),
  dimensionHeight: z.string(),
  dimensionDepth: z.string(),
  compressibility: z.custom<VolumeCompressibility | ''>(),
  volumeConfidence: z.number(),
  orientation: z.custom<ItemOrientation>(),
});

export type PhysicalSectionFormValues = z.infer<typeof physicalSectionSchema>;
