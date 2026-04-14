import Dexie, { type EntityTable } from 'dexie'

export interface Item {
  id: string // UUID
  creationTime: number
  name: string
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
  model: 'gemini-3.1-flash-lite-preview'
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

export { db }
