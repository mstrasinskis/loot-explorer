import Dexie, { type EntityTable } from 'dexie'

export interface Item {
  id: string // UUID
  creationTime: number
  name: string
  description?: string
  photo: string // base64 string
  tags: string[]
  color: string
  material: string
  purchaseDate: number
  purchasePrice: number
  weight?: number // Weight in kg
}

const db = new Dexie('SaccusDB') as Dexie & {
  items: EntityTable<Item, 'id'>
}

db.version(1).stores({
  items: 'id, name, creationTime' // Primary key and indexed fields
})

export { db }
