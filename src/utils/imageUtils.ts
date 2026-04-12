import { MAX_IMAGE_SIZE } from '../constants';

/**
 * Resizes a base64 image or Blob to a maximum dimension of MAX_IMAGE_SIZE.
 * Returns an optimized base64 string.
 */
export const resizeImage = (file: File | Blob): Promise<string> => {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.readAsDataURL(file);
    reader.onload = (event) => {
      const img = new Image();
      img.src = event.target?.result as string;
      img.onload = () => {
        const canvas = document.createElement('canvas');
        let width = img.width;
        let height = img.height;

        if (width > height) {
          if (width > MAX_IMAGE_SIZE) {
            height *= MAX_IMAGE_SIZE / width;
            width = MAX_IMAGE_SIZE;
          }
        } else {
          if (height > MAX_IMAGE_SIZE) {
            width *= MAX_IMAGE_SIZE / height;
            height = MAX_IMAGE_SIZE;
          }
        }

        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext('2d');
        if (!ctx) {
          reject(new Error('Failed to get canvas context'));
          return;
        }

        ctx.drawImage(img, 0, 0, width, height);
        // Optimize by using jpeg and 0.8 quality
        const dataUrl = canvas.toDataURL('image/jpeg', 0.8);
        resolve(dataUrl);
      };
      img.onerror = (err) => reject(err);
    };
    reader.onerror = (err) => reject(err);
  });
};

/**
 * Crops an image based on normalized 0-1000 coordinates [ymin, xmin, ymax, xmax].
 */
export const cropImage = (base64: string, box_2d: [number, number, number, number]): Promise<string> => {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.src = base64;
    img.onload = () => {
      const [ymin, xmin, ymax, xmax] = box_2d;
      
      let left = (xmin / 1000) * img.width;
      let top = (ymin / 1000) * img.height;
      let width = ((xmax - xmin) / 1000) * img.width;
      let height = ((ymax - ymin) / 1000) * img.height;

      // Make it square: expand the smaller side and center the object
      const size = Math.max(width, height);
      
      // Adjust left/top to center the original crop within the new square
      left = left - (size - width) / 2;
      top = top - (size - height) / 2;

      // Ensure the square crop stays within image boundaries
      // 1. Clamp to 0
      if (left < 0) left = 0;
      if (top < 0) top = 0;
      
      // 2. Clamp to image dimensions
      let finalSize = size;
      if (left + finalSize > img.width) {
        finalSize = img.width - left;
      }
      if (top + finalSize > img.height) {
        finalSize = img.height - top;
      }
      
      // 3. Re-adjust size to maintain squareness if clamped by boundaries
      // (Simplified: we'll use the smallest available dimension to keep it square)
      const squareSize = Math.min(finalSize, img.width - left, img.height - top);

      const canvas = document.createElement('canvas');
      canvas.width = squareSize;
      canvas.height = squareSize;
      const ctx = canvas.getContext('2d');
      
      if (!ctx) {
        reject(new Error('Failed to get canvas context'));
        return;
      }

      ctx.drawImage(img, left, top, squareSize, squareSize, 0, 0, squareSize, squareSize);
      resolve(canvas.toDataURL('image/jpeg', 0.8));
    };
    img.onerror = (err) => reject(err);
  });
};
