import { useCallback } from 'react';
import type { AppDialogOptions } from '../components/app/AppDialog';

/** The alert for a capture that gave no photo, from the camera or from reading its file. */
export const PHOTO_CAPTURE_FAILED_ALERT: AppDialogOptions = {
  title: 'Photo capture failed',
  message: 'The camera could not provide a photo. Please try again.',
  variant: 'danger',
};

/**
 * Custom hook for interacting with the device's camera.
 * Uses the native <input capture> attribute which is highly reliable on mobile
 * and often works without HTTPS for local development.
 */
export const useCamera = () => {
  const capturePhoto = useCallback((): Promise<File | null> => {
    return new Promise((resolve, reject) => {
      const input = document.createElement('input');
      input.type = 'file';
      input.accept = 'image/*';

      // 'environment' forces the rear camera and typically
      // bypasses the "Photo Library/Take Photo" menu on iOS/Android,
      // going straight to the camera app.
      input.capture = 'environment';

      input.onchange = (event) => {
        const target = event.target as HTMLInputElement;
        const file = target.files?.[0] || null;
        resolve(file);
      };

      // Handle user cancellation
      input.oncancel = () => {
        resolve(null);
      };

      // In case the browser doesn't support the capture attribute
      // and fails to open anything (rare on modern mobile)
      try {
        input.click();
      } catch (err) {
        console.error('Camera trigger error:', err);
        reject(err instanceof Error ? err : new Error('Could not trigger camera.'));
      }
    });
  }, []);

  return { capturePhoto };
};
