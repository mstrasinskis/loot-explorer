import type { Page } from '@playwright/test'

export const getStoredItemById = async (
  page: Page,
  itemId: string,
): Promise<Record<string, unknown> | undefined> => {
  return page.evaluate(async (targetItemId) => {
    const openRequest = window.indexedDB.open('SaccusDB')

    const db = await new Promise<IDBDatabase>((resolve, reject) => {
      openRequest.onerror = () => reject(openRequest.error)
      openRequest.onsuccess = () => resolve(openRequest.result)
    })

    try {
      const transaction = db.transaction('items', 'readonly')
      const store = transaction.objectStore('items')
      const getRequest = store.get(targetItemId)

      return await new Promise<Record<string, unknown> | undefined>((resolve, reject) => {
        getRequest.onerror = () => reject(getRequest.error)
        getRequest.onsuccess = () => resolve(getRequest.result as Record<string, unknown> | undefined)
      })
    } finally {
      db.close()
    }
  }, itemId)
}
