import { useCallback } from 'react';

/**
 * Custom hook for interacting with the device's camera.
 * Uses MediaDevices API for a true camera-only capture.
 */
export const useCamera = () => {
  const capturePhoto = useCallback((): Promise<File | null> => {
    return new Promise(async (resolve) => {
      try {
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
          alert('Camera is not supported on this browser/device.');
          resolve(null);
          return;
        }

        // Request camera access
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: 'environment' }, // Prefer rear camera
          audio: false,
        });

        // Create a hidden video element to stream the camera
        const video = document.createElement('video');
        video.srcObject = stream;
        video.setAttribute('playsinline', 'true'); // Required for iOS
        await video.play();

        // Give it a moment to stabilize/focus
        await new Promise((r) => setTimeout(r, 500));

        // Create a canvas to capture the frame
        const canvas = document.createElement('canvas');
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        const ctx = canvas.getContext('2d');
        
        if (ctx) {
          ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
          
          // Convert canvas to a Blob
          canvas.toBlob((blob) => {
            if (blob) {
              const file = new File([blob], `capture_${Date.now()}.jpg`, { type: 'image/jpeg' });
              resolve(file);
            } else {
              resolve(null);
            }
            
            // Clean up
            stream.getTracks().forEach(track => track.stop());
            video.srcObject = null;
          }, 'image/jpeg', 0.9);
        } else {
          resolve(null);
          stream.getTracks().forEach(track => track.stop());
        }
      } catch (error) {
        console.error('Camera capture error:', error);
        alert('Could not access camera. Please check permissions.');
        resolve(null);
      }
    });
  }, []);

  return { capturePhoto };
};
