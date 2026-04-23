import { db, type Item, type ItemDetectedFields, type ItemPhoto } from './db'
import { THUMBNAIL_IMAGE_SIZE } from './constants'
import { normalizeItemIsPresent, normalizeItemPurchasePrice } from './itemPresent'
import { LEGACY_PURCHASE_DATE_INPUT, normalizePurchaseDateInput } from './itemPurchaseDate'
import { resizeImage } from './utils/imageUtils'

const normalizePhoto = (photo: string): string => photo.trim()

type ItemWriteInput = Omit<Item, 'detected'> & {
  detected?: Partial<ItemDetectedFields>
}

const isRecord = (value: unknown): value is Record<string, unknown> => (
  typeof value === 'object' && value !== null
)

const isStringArray = (value: unknown): value is string[] => (
  Array.isArray(value) && value.every((entry) => typeof entry === 'string')
)

export const createDetectedSnapshot = (item: ItemWriteInput): ItemDetectedFields => ({
  name: item.name,
  owner: item.owner.trim() || 'me',
  description: item.description,
  size: item.size,
  tags: [...item.tags],
  color: item.color,
  material: item.material,
  weight: item.weight,
})

const isCompleteDetectedSnapshot = (value: unknown): value is ItemDetectedFields => {
  if (!isRecord(value)) {
    return false
  }

  return typeof value.name === 'string'
    && typeof value.owner === 'string'
    && typeof value.description === 'string'
    && typeof value.size === 'string'
    && isStringArray(value.tags)
    && typeof value.color === 'string'
    && typeof value.material === 'string'
    && (value.weight === undefined || typeof value.weight === 'number')
}

const normalizeDetectedSnapshot = (item: ItemWriteInput): ItemDetectedFields => {
  const detected = isRecord(item.detected) ? item.detected : {}

  return {
    name: typeof detected.name === 'string' ? detected.name : item.name,
    owner: typeof detected.owner === 'string' && detected.owner.trim() !== '' ? detected.owner : item.owner.trim() || 'me',
    description: typeof detected.description === 'string' ? detected.description : item.description,
    size: typeof detected.size === 'string' ? detected.size as ItemDetectedFields['size'] : item.size,
    tags: isStringArray(detected.tags) ? [...detected.tags] : [...item.tags],
    color: typeof detected.color === 'string' ? detected.color : item.color,
    material: typeof detected.material === 'string' ? detected.material : item.material,
    weight: typeof detected.weight === 'number'
      ? detected.weight
      : item.weight,
  }
}

const normalizeItem = (item: ItemWriteInput): Item => {
  const isPresent = normalizeItemIsPresent(item.isPresent)
  const fallbackEditedTime = Number.isFinite(item.creationTime) ? item.creationTime : Date.now()

  return {
    ...item,
    isPresent,
    detected: normalizeDetectedSnapshot(item),
    lastEditedTime: Number.isFinite(item.lastEditedTime) ? item.lastEditedTime : fallbackEditedTime,
    purchaseDateInput: normalizePurchaseDateInput(item.purchaseDateInput, LEGACY_PURCHASE_DATE_INPUT),
    purchasePrice: normalizeItemPurchasePrice(item.purchasePrice, isPresent),
  }
}

const needsDetectedMigration = (item: ItemWriteInput): boolean => !isCompleteDetectedSnapshot(item.detected)

const scheduleDetectedMigration = (itemId: string, detected: ItemDetectedFields): void => {
  setTimeout(() => {
    void db.items.update(itemId, { detected }).catch((error) => {
      console.error('Failed to persist detected item migration:', error)
    })
  }, 0)
}

export const normalizeItemForRead = async (item: Item): Promise<Item> => {
  const normalizedItem = normalizeItem(item)

  if (needsDetectedMigration(item)) {
    scheduleDetectedMigration(item.id, normalizedItem.detected)
  }

  return normalizedItem
}

export const getItemById = async (itemId: string): Promise<Item | null> => {
  const item = await db.items.get(itemId)
  return item ? normalizeItemForRead(item) : null
}

export const getAllItems = async (): Promise<Item[]> => {
  const items = await db.items.toArray()
  return Promise.all(items.map((item) => normalizeItemForRead(item)))
}

const createThumbnail = async (photo: string): Promise<string> => resizeImage(photo, THUMBNAIL_IMAGE_SIZE)

const scheduleThumbnailMigration = (photoRecord: ItemPhoto, normalizedPhoto: string, thumbnail: string): void => {
  setTimeout(() => {
    void db.transaction('rw', db.items, db.itemPhotos, async () => {
      await db.itemPhotos.update(photoRecord.itemId, {
        photo: normalizedPhoto,
        thumbnail,
      })
      await db.items.update(photoRecord.itemId, { thumbnail })
    }).catch((error) => {
      console.error('Failed to persist item thumbnail migration:', error)
    })
  }, 0)
}

const ensureItemPhotoThumbnail = async (photoRecord: ItemPhoto): Promise<ItemPhoto> => {
  const normalizedPhoto = normalizePhoto(photoRecord.photo)
  const hasThumbnail = typeof photoRecord.thumbnail === 'string' && photoRecord.thumbnail.trim() !== ''

  if (normalizedPhoto === '' || hasThumbnail) {
    return photoRecord
  }

  const thumbnail = await createThumbnail(normalizedPhoto)
  scheduleThumbnailMigration(photoRecord, normalizedPhoto, thumbnail)

  return {
    ...photoRecord,
    photo: normalizedPhoto,
    thumbnail,
  }
}

export const getItemPhoto = async (itemId: string): Promise<ItemPhoto | null> => {
  const photoRecord = await db.itemPhotos.get(itemId)
  return photoRecord ? ensureItemPhotoThumbnail(photoRecord) : null
}

export const getItemPhotosByItemIds = async (itemIds: string[]): Promise<ItemPhoto[]> => {
  if (itemIds.length === 0) {
    return []
  }

  const photoRecords = await db.itemPhotos.where('itemId').anyOf(itemIds).toArray()
  return Promise.all(photoRecords.map((photoRecord) => ensureItemPhotoThumbnail(photoRecord)))
}

export const getAllItemPhotos = async (): Promise<ItemPhoto[]> => {
  const photoRecords = await db.itemPhotos.toArray()
  return Promise.all(photoRecords.map((photoRecord) => ensureItemPhotoThumbnail(photoRecord)))
}

export const saveItemWithPhoto = async (item: ItemWriteInput, photo: string): Promise<void> => {
  const normalizedPhoto = normalizePhoto(photo)
  const thumbnail = normalizedPhoto === '' ? undefined : await createThumbnail(normalizedPhoto)

  await db.transaction('rw', db.items, db.itemPhotos, async () => {
    const existingItem = await db.items.get(item.id)
    const normalizedItem = normalizeItem({
      ...item,
      detected: existingItem?.detected ?? item.detected ?? createDetectedSnapshot(item),
      thumbnail,
      lastEditedTime: existingItem ? Date.now() : item.creationTime,
    })

    await db.items.put(normalizedItem)

    if (normalizedPhoto !== '') {
      const photoRecord: ItemPhoto = {
        itemId: normalizedItem.id,
        photo: normalizedPhoto,
        thumbnail,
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
