import type { AnnualUsageFrequency } from '../../../annualUsageFrequency'
import type { Item, ItemDetectedFields } from '../../../db'
import type { PurchaseDateInput } from '../../../itemPurchaseDate'
import type { GeminiDetectedItem } from '../../../services/gemini'
import type { UsageHistoryEntry } from '../../../usageHistory'
import type { ItemSize } from '../../item/itemFormSchema'

export interface PendingItem extends Omit<GeminiDetectedItem, 'weight'> {
  id: string
  owner: string
  description: string
  size: ItemSize
  croppedPhoto: string
  purchaseDate: number
  purchaseDateInput: PurchaseDateInput
  annualUpkeep: number
  annualUsageFrequency: AnnualUsageFrequency
  usageHistory: UsageHistoryEntry[]
  storedIn: string
  isContainer: boolean
  isPresent: boolean
  ignored: boolean
  weight?: number
  detected: ItemDetectedFields
}

export interface CaptureLocationState {
  photoPreview?: string
  sourcePhoto?: string
}

export interface SimilarExistingItem {
  item: Item
  photo: string | null
  score: number
}
