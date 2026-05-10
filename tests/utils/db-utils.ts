import type { Page } from '@playwright/test';

type StoredItemInput = {
  id: string;
  creationTime: number;
  lastEditedTime?: number;
  name: string;
  owner: string;
  description: string;
  size: string;
  tags: string[];
  color: string;
  material: string;
  purchaseDate: number;
  purchaseDateInput: string;
  purchasePrice: number;
  annualUpkeep?: number;
  annualUsageFrequency?: number;
  usageHistory?: [number, string][];
  storedIn?: string;
  isContainer?: boolean;
  isPresent: boolean;
  weight?: number;
  thumbnail?: string;
  detected: {
    name: string;
    owner: string;
    description: string;
    size: string;
    tags: string[];
    color: string;
    material: string;
    weight?: number;
  };
};

type ItemPhotoInput = {
  itemId: string;
  photo: string;
  thumbnail?: string;
  updatedAt: number;
};

export const waitForSaccusDbStores = async (page: Page): Promise<void> => {
  await page.waitForFunction(async () => {
    if (typeof indexedDB.databases !== 'function') {
      return false;
    }

    const databases = await indexedDB.databases();
    const hasSaccusDb = databases.some((database) => database.name === 'SaccusDB');
    if (!hasSaccusDb) {
      return false;
    }

    const openRequest = indexedDB.open('SaccusDB');
    const db = await new Promise<IDBDatabase>((resolve, reject) => {
      openRequest.onerror = () => reject(openRequest.error);
      openRequest.onsuccess = () => resolve(openRequest.result);
    });

    try {
      return db.objectStoreNames.contains('items') && db.objectStoreNames.contains('itemPhotos');
    } finally {
      db.close();
    }
  });
};

export const getStoredItemById = async (
  page: Page,
  itemId: string,
): Promise<Record<string, unknown> | undefined> => {
  return page.evaluate(async (targetItemId) => {
    const openRequest = window.indexedDB.open('SaccusDB');
    const db = await new Promise<IDBDatabase>((resolve, reject) => {
      openRequest.onerror = () => reject(openRequest.error);
      openRequest.onsuccess = () => resolve(openRequest.result);
    });

    try {
      const transaction = db.transaction('items', 'readonly');
      const store = transaction.objectStore('items');
      const getRequest = store.get(targetItemId);

      return await new Promise<Record<string, unknown> | undefined>((resolve, reject) => {
        getRequest.onerror = () => reject(getRequest.error);
        getRequest.onsuccess = () =>
          resolve(getRequest.result as Record<string, unknown> | undefined);
      });
    } finally {
      db.close();
    }
  }, itemId);
};

export const getStoredItemPhotoById = async (
  page: Page,
  itemId: string,
): Promise<Record<string, unknown> | undefined> => {
  return page.evaluate(async (targetItemId) => {
    const openRequest = window.indexedDB.open('SaccusDB');
    const db = await new Promise<IDBDatabase>((resolve, reject) => {
      openRequest.onerror = () => reject(openRequest.error);
      openRequest.onsuccess = () => resolve(openRequest.result);
    });

    try {
      const transaction = db.transaction('itemPhotos', 'readonly');
      const store = transaction.objectStore('itemPhotos');
      const getRequest = store.get(targetItemId);

      return await new Promise<Record<string, unknown> | undefined>((resolve, reject) => {
        getRequest.onerror = () => reject(getRequest.error);
        getRequest.onsuccess = () =>
          resolve(getRequest.result as Record<string, unknown> | undefined);
      });
    } finally {
      db.close();
    }
  }, itemId);
};

export const putStoredItem = async (page: Page, item: StoredItemInput): Promise<void> => {
  await page.evaluate(async (itemToStore) => {
    const openRequest = window.indexedDB.open('SaccusDB');
    const db = await new Promise<IDBDatabase>((resolve, reject) => {
      openRequest.onerror = () => reject(openRequest.error);
      openRequest.onsuccess = () => resolve(openRequest.result);
    });

    try {
      await new Promise<void>((resolve, reject) => {
        const transaction = db.transaction('items', 'readwrite');
        const store = transaction.objectStore('items');
        const putRequest = store.put(itemToStore);

        putRequest.onerror = () => reject(putRequest.error);
        transaction.oncomplete = () => resolve();
        transaction.onerror = () => reject(transaction.error);
      });
    } finally {
      db.close();
    }
  }, item);
};

export const putItemPhotoRecord = async (page: Page, itemPhoto: ItemPhotoInput): Promise<void> => {
  await page.evaluate(async (photoRecord) => {
    const openRequest = window.indexedDB.open('SaccusDB');
    const db = await new Promise<IDBDatabase>((resolve, reject) => {
      openRequest.onerror = () => reject(openRequest.error);
      openRequest.onsuccess = () => resolve(openRequest.result);
    });

    try {
      await new Promise<void>((resolve, reject) => {
        const transaction = db.transaction('itemPhotos', 'readwrite');
        const store = transaction.objectStore('itemPhotos');
        const putRequest = store.put(photoRecord);

        putRequest.onerror = () => reject(putRequest.error);
        transaction.oncomplete = () => resolve();
        transaction.onerror = () => reject(transaction.error);
      });
    } finally {
      db.close();
    }
  }, itemPhoto);
};
