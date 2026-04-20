import { db, type Item, type ItemPhoto } from './db'
import { normalizeItemIsPresent, normalizeItemPurchasePrice } from './itemPresent'
import { LEGACY_PURCHASE_DATE_INPUT, normalizePurchaseDateInput } from './itemPurchaseDate'

const normalizePhoto = (photo: string): string => photo.trim()
const normalizeItem = (item: Item): Item => {
  const isPresent = normalizeItemIsPresent(item.isPresent)
  const fallbackEditedTime = Number.isFinite(item.creationTime) ? item.creationTime : Date.now()

  return {
    ...item,
    isPresent,
    lastEditedTime: Number.isFinite(item.lastEditedTime) ? item.lastEditedTime : fallbackEditedTime,
    purchaseDateInput: normalizePurchaseDateInput(item.purchaseDateInput, LEGACY_PURCHASE_DATE_INPUT),
    purchasePrice: normalizeItemPurchasePrice(item.purchasePrice, isPresent),
  }
}

export const saveItemWithPhoto = async (item: Item, photo: string): Promise<void> => {
  const normalizedPhoto = normalizePhoto(photo)

  await db.transaction('rw', db.items, db.itemPhotos, async () => {
    const existingItem = await db.items.get(item.id)
    const normalizedItem = normalizeItem({
      ...item,
      lastEditedTime: existingItem ? Date.now() : item.creationTime,
    })

    await db.items.put(normalizedItem)

    if (normalizedPhoto !== '') {
      const photoRecord: ItemPhoto = {
        itemId: normalizedItem.id,
        photo: normalizedPhoto,
        updatedAt: Date.now(),
      }
      await db.itemPhotos.put(photoRecord)
    } else {
      await db.itemPhotos.delete(normalizedItem.id)
    }
  })
}

export const deleteItemWithPhoto = async (itemId: string): Promise<void> => {
  await db.transaction('rw', db.items, db.itemPhotos, async () => {
    await db.items.delete(itemId)
    await db.itemPhotos.delete(itemId)
  })
}

export const clearAllItemData = async (): Promise<void> => {
  await db.transaction('rw', db.items, db.itemPhotos, async () => {
    await db.items.clear()
    await db.itemPhotos.clear()
  })
}
