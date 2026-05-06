import type { AnnualUsageFrequency } from '../../../annualUsageFrequency'
import type { Item, ItemDetectedFields } from '../../../db'
import type { ItemCategory } from '../../../itemCategory'
import type { PurchaseDateInput } from '../../../itemPurchaseDate'
import type { GeminiDetectedItem } from '../../../services/gemini'
import type { ItemSize } from '../../item/itemFormSchema'

export interface PendingItem extends Omit<GeminiDetectedItem, 'weight'> {
  id: string
  owner: string
  description: string
  size: ItemSize
  category: ItemCategory
  croppedPhoto: string
  purchaseDate: number
  purchaseDateInput: PurchaseDateInput
  annualUpkeep: number
  annualUsageFrequency: AnnualUsageFrequency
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
