import type { AppDialogOptions } from '../components/app/AppDialog';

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
