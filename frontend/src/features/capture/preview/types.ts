import type { AnnualUsageFrequency } from '../../../annualUsageFrequency';
import type { Item, ItemDetectedFields } from '../../../itemTypes';
import type { PurchaseDateInput } from '../../../itemPurchaseDate';
import type { UsageFrequencyInput } from '../../../usageFrequencyInput';
import type { DetectedItem } from '../services/recognitionApi';
import type { ItemSize } from '../../inventory/itemFormSchema';

export interface PendingItem extends DetectedItem {
  id: string;
  description: string;
  size: ItemSize;
  croppedPhoto: string;
  purchaseDate: number;
  purchaseDateInput: PurchaseDateInput;
  annualUpkeep: number;
  annualUsageFrequency: AnnualUsageFrequency;
  usageFrequencyInput: UsageFrequencyInput;
  storedIn: string;
  isContainer: boolean;
  isPresent: boolean;
  ignored: boolean;
  detected: ItemDetectedFields;
}

export interface CaptureLocationState {
  photoPreview?: string;
  sourcePhoto?: string;
}

export interface SimilarExistingItem {
  item: Item;
  photo: string | null;
  score: number;
}
