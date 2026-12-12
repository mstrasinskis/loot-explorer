import type { AppDialogOptions } from '../components/app/AppDialog';
import { fileToDataUrl, resizeImage } from './imageUtils';

/** The alert for a capture that gave no photo, from the camera or from reading its file. */
export const PHOTO_CAPTURE_FAILED_ALERT: AppDialogOptions = {
  title: 'Photo capture failed',
  message: 'The camera could not provide a photo. Please try again.',
  variant: 'danger',
};

/**
 * Take a photo through a file input with `capture`, which mobile browsers answer with the camera,
 * without HTTPS on the author's machine. Resolves with the photo, or null when the user cancels.
 * Called in the click handler itself, so that the mobile browser allows the camera.
 */
export const capturePhoto = (): Promise<File | null> =>
  new Promise((resolve, reject) => {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = 'image/*';
    // The rear camera, and on iOS and Android the camera app itself instead of the
    // "Photo Library / Take Photo" menu.
    input.capture = 'environment';
    input.onchange = () => resolve(input.files?.[0] ?? null);
    input.oncancel = () => resolve(null);
    try {
      input.click();
    } catch (error) {
      reject(error instanceof Error ? error : new Error('Could not open the camera.'));
    }
  });

// The last photo taken, as taken. A history entry carries a photo resized, never as taken: WebKit
// allows a page 64 MB of history state in all, of which going back frees nothing, so a few photos
// as taken spent it, and the next navigation then loaded its page anew, without the photo.
let lastPhoto: { photoPreview: string; sourcePhoto: string } | null = null;

/**
 * Read a photo that the camera gave: resolves with the photo resized, for the recognition and for
 * the history entry, and keeps the photo as taken for `photoAsTaken()`.
 */
export const readTakenPhoto = async (file: File): Promise<string> => {
  const sourcePhoto = await fileToDataUrl(file);
  const photoPreview = await resizeImage(sourcePhoto);
  lastPhoto = { photoPreview, sourcePhoto };
  return photoPreview;
};

/**
 * The photo as taken of a resized photo, from which the crops of the things on it keep their
 * detail, while it is the last photo taken. Otherwise, as after a reload of the page, the resized
 * photo itself.
 */
export const photoAsTaken = (photoPreview: string): string =>
  lastPhoto?.photoPreview === photoPreview ? lastPhoto.sourcePhoto : photoPreview;
