import type { AppDialogOptions } from '../components/app/AppDialog';
import { fileToDataUrl, resizeImage, UnreadableImageError } from './imageUtils';

const PHOTO_CAPTURE_FAILED_ALERT: AppDialogOptions = {
  title: 'Photo capture failed',
  message: 'The camera could not provide a photo. Please try again.',
  variant: 'danger',
};

// A file picked on the desktop, or from the phone's files, that the browser cannot show, such as
// a PDF: no camera was involved.
const NOT_AN_IMAGE_ALERT: AppDialogOptions = {
  title: 'Not an image',
  message: 'This file could not be opened as an image. Please choose a photo.',
  variant: 'danger',
};

/** The alert for a capture that gave no photo: from the camera, or a file that is no image. */
export const photoFailureAlert = (error: unknown): AppDialogOptions =>
  error instanceof UnreadableImageError ? NOT_AN_IMAGE_ALERT : PHOTO_CAPTURE_FAILED_ALERT;

// The input whose camera is open. WebKit does not keep an input alive for its open camera or photo
// picker, so an input that nothing else held could be collected meanwhile, and then the photo
// taken came to nothing, with no change and no cancel: now and then the camera closed and nothing
// followed.
let openInput: HTMLInputElement | null = null;

/**
 * Take photos through a file input, without HTTPS on the author's machine. A phone offers its own
 * choice, which on an iPhone is *Photo Library*, *Take Photo* and *Choose Files*, and a computer
 * opens its file picker. Without `capture`, which would open the camera alone: a phone's choice
 * then has the camera and the library both. With `multiple`, the library and the file picker take
 * several photos, in the order chosen; the camera takes one. Resolves with the photos, none when
 * the user cancels. Called in the click handler itself, so that the mobile browser allows the
 * camera.
 */
export const pickPhotos = ({ multiple = false } = {}): Promise<File[]> =>
  new Promise((resolve, reject) => {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = 'image/*';
    input.multiple = multiple;
    const settle = (files: File[]) => {
      if (openInput === input) openInput = null;
      resolve(files);
    };
    input.onchange = () => settle(Array.from(input.files ?? []));
    input.oncancel = () => settle([]);
    openInput = input;
    try {
      input.click();
    } catch (error) {
      openInput = null;
      reject(error instanceof Error ? error : new Error('Could not open the camera.'));
    }
  });

/** Take one photo, as `pickPhotos()` does: resolves with it, or null when the user cancels. */
export const capturePhoto = async (): Promise<File | null> => (await pickPhotos())[0] ?? null;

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
 * A photo resized, as `readTakenPhoto()` resizes it, without keeping it as taken: a photo of a
 * capture that waits for its turn, since a phone's photo can weigh 17 MB, and ten as taken would
 * hold the page's memory.
 */
export const resizeTakenPhoto = async (file: File): Promise<string> =>
  resizeImage(await fileToDataUrl(file));

/** Keep a photo as taken for `photoAsTaken()`, once its turn comes, under its resized photo. */
export const keepTakenPhoto = async (file: File, photoPreview: string): Promise<void> => {
  lastPhoto = { photoPreview, sourcePhoto: await fileToDataUrl(file) };
};

/**
 * The photo as taken of a resized photo, from which the crops of the things on it keep their
 * detail, while it is the last photo taken. Otherwise, as after a reload of the page, the resized
 * photo itself.
 */
export const photoAsTaken = (photoPreview: string): string =>
  lastPhoto?.photoPreview === photoPreview ? lastPhoto.sourcePhoto : photoPreview;
