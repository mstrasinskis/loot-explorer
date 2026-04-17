import { db, type Item, type ItemPhoto } from './db'

const normalizePhoto = (photo: string): string => photo.trim()

export const saveItemWithPhoto = async (item: Item, photo: string): Promise<void> => {
  const normalizedPhoto = normalizePhoto(photo)

  await db.transaction('rw', db.items, db.itemPhotos, async () => {
    await db.items.put(item)

    if (normalizedPhoto !== '') {
      const photoRecord: ItemPhoto = {
        itemId: item.id,
        photo: normalizedPhoto,
        updatedAt: Date.now(),
      }
      await db.itemPhotos.put(photoRecord)
    } else {
      await db.itemPhotos.delete(item.id)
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
