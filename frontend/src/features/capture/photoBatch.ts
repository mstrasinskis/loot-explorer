import { v4 as uuidv4 } from 'uuid';

/** The most photos that one capture takes. More chosen are left out, and the person is told. */
export const MAX_PHOTOS = 10;

/**
 * The photos of a capture, the first of them under review and the rest waiting their turn, held
 * in memory between the camera button and the review, never in the history: a reload of the page
 * keeps the photo under review and loses the rest. One capture at a time: a new one replaces it.
 */
export type PhotoBatch = { id: string; files: File[] };

let batch: PhotoBatch | null = null;

/** Hold the photos of a new capture, and return the ID that its history entries carry. */
export const startPhotoBatch = (files: File[]): string => {
  batch = { id: uuidv4(), files };
  return batch.id;
};

/** The capture's photos, while the page holds the capture that the ID names. */
export const findPhotoBatch = (id: string | undefined): PhotoBatch | null =>
  batch !== null && batch.id === id ? batch : null;
