import Dexie, { type EntityTable } from 'dexie'
import type { RecognitionModel } from './aiModels'

export interface Item {
  id: string // UUID
  creationTime: number
  name: string
  owner: string
  description: string
  photo: string // base64 string
  tags: string[]
  color: string
  material: string
  purchaseDate: number
  purchasePrice: number
  weight?: number // Weight in kg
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
  'ai-requests': EntityTable<AiRequestMeta, 'id'>
}

db.version(1).stores({
  items: 'id, name, creationTime' // Primary key and indexed fields
})

db.version(2).stores({
  items: 'id, name, creationTime',
  'ai-requests': '++id, timestamp, type',
})

db.version(3).stores({
  items: 'id, name, creationTime, owner',
  'ai-requests': '++id, timestamp, type',
}).upgrade(async (transaction) => {
  await transaction.table('items').toCollection().modify((item: Partial<Item>) => {
    if (typeof item.owner !== 'string' || item.owner.trim() === '') {
      item.owner = 'me'
    }
  })
})

db.version(4).stores({
  items: 'id, name, creationTime, owner',
  'ai-requests': '++id, timestamp, type',
}).upgrade(async (transaction) => {
  await transaction.table('items').toCollection().modify((item: Partial<Item>) => {
    if (typeof item.owner !== 'string' || item.owner.trim() === '') {
      item.owner = 'me'
    }
    if (typeof item.description !== 'string') {
      item.description = ''
    }
  })
})

export { db }
