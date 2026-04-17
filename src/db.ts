import Dexie, { type EntityTable } from 'dexie'
import type { RecognitionModel } from './aiModels'
import type { ItemSize } from './itemSize'

export interface Item {
  id: string
  creationTime: number
  name: string
  owner: string
  description: string
  size: ItemSize
  tags: string[]
  color: string
  material: string
  purchaseDate: number
  purchasePrice: number
  weight?: number
}

export interface ItemPhoto {
  itemId: string
  photo: string
  updatedAt: number
}

export interface AiRequestMeta {
  id?: number
  timestamp: number
  type: 'recognition'
  model: RecognitionModel
  requestSize: number
  response: string
  tokens: Record<string, unknown> | null
  cents: number
}

const db = new Dexie('SaccusDB') as Dexie & {
  items: EntityTable<Item, 'id'>
  itemPhotos: EntityTable<ItemPhoto, 'itemId'>
  'ai-requests': EntityTable<AiRequestMeta, 'id'>
}

db.version(6).stores({
  items: 'id, name, creationTime, owner',
  itemPhotos: 'itemId, updatedAt',
  'ai-requests': '++id, timestamp, type',
}).upgrade(async (transaction) => {
  // This schema intentionally breaks compatibility with the old inline-photo item records.
  // If an older local DB exists, wipe it so the app starts from a clean state.
  await transaction.table('items').clear()
  await transaction.table('itemPhotos').clear()
  await transaction.table('ai-requests').clear()
})

export { db }
