import { useCallback } from 'react';

/**
 * Custom hook for interacting with the device's camera.
 */
export const useCamera = () => {
  const capturePhoto = useCallback((): Promise<File | null> => {
    return new Promise((resolve) => {
      // Check if the camera API is supported via input element
      const input = document.createElement('input');
      input.type = 'file';
      input.accept = 'image/*';
      input.capture = 'environment'; // Prefer rear camera on mobile

      input.onchange = (event) => {
        const target = event.target as HTMLInputElement;
        const file = target.files?.[0] || null;
        resolve(file);
      };

      // Handle user cancellation if possible (not always reliable across all browsers)
      input.oncancel = () => {
        resolve(null);
      };

      // Check for camera support - this is a basic check. 
      // Most modern browsers/OSs support <input type="file" accept="image/*" capture="environment">
      // as a bridge to the native camera.
      if (!('capture' in input)) {
        alert('Camera is not supported on this browser/device.');
        resolve(null);
        return;
      }

      input.click();
    });
  }, []);

  return { capturePhoto };
};
