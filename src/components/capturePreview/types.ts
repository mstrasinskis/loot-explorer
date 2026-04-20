import type { Item } from '../../db'
import type { PurchaseDateInput } from '../../itemPurchaseDate'
import type { GeminiDetectedItem } from '../../services/gemini'
import type { ItemSize } from '../itemFormSchema'

export interface PendingItem extends Omit<GeminiDetectedItem, 'weight'> {
  id: string
  owner: string
  description: string
  size: ItemSize
  croppedPhoto: string
  purchaseDate: number
  purchaseDateInput: PurchaseDateInput
  isPresent: boolean
  ignored: boolean
  weight?: number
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
