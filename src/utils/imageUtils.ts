import { MAX_IMAGE_SIZE } from '../constants';

const fileToDataUrlInternal = (file: File | Blob): Promise<string> => {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.readAsDataURL(file);
    reader.onload = (event) => resolve(event.target?.result as string);
    reader.onerror = (err) => reject(err);
  });
};

const loadImageFromDataUrl = (dataUrl: string): Promise<HTMLImageElement> => {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.src = dataUrl;
    img.onload = () => resolve(img);
    img.onerror = (err) => reject(err);
  });
};

/**
 * Converts a file/blob to a base64 data URL.
 */
export const fileToDataUrl = (file: File | Blob): Promise<string> => fileToDataUrlInternal(file);

/**
 * Resizes a base64 image or Blob to a maximum dimension.
 * Returns an optimized base64 string.
 */
export const resizeImage = async (
  source: File | Blob | string,
  maxSize: number = MAX_IMAGE_SIZE
): Promise<string> => {
  const dataUrl = typeof source === 'string' ? source : await fileToDataUrlInternal(source);
  const img = await loadImageFromDataUrl(dataUrl);

  const canvas = document.createElement('canvas');
  let width = img.width;
  let height = img.height;

  if (width > height) {
    if (width > maxSize) {
      height *= maxSize / width;
      width = maxSize;
    }
  } else {
    if (height > maxSize) {
      width *= maxSize / height;
      height = maxSize;
    }
  }

  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  if (!ctx) {
    throw new Error('Failed to get canvas context');
  }

  ctx.drawImage(img, 0, 0, width, height);
  // Optimize by using jpeg and 0.8 quality
  return canvas.toDataURL('image/jpeg', 0.8);
};

/**
 * Crops an image based on normalized 0-1000 coordinates [ymin, xmin, ymax, xmax].
 * Ensures the output is always a square by expanding the smaller dimension.
 * @param base64 - Original image base64
 * @param box_2d - Normalized coordinates from Gemini
 * @param extraPaddingPercent - Percentage of the max dimension to add as padding to all sides (default: 10)
 */
export const cropImage = (
  base64: string, 
  box_2d: [number, number, number, number],
  extraPaddingPercent: number = 10
): Promise<string> => {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.src = base64;
    img.onload = () => {
      const [ymin, xmin, ymax, xmax] = box_2d;
      
      const origLeft = (xmin / 1000) * img.width;
      const origTop = (ymin / 1000) * img.height;
      const origWidth = ((xmax - xmin) / 1000) * img.width;
      const origHeight = ((ymax - ymin) / 1000) * img.height;

      // Make it square: identify the base size
      const maxSide = Math.max(origWidth, origHeight);
      
      // Calculate padding based on the maximum dimension
      const padding = maxSide * (extraPaddingPercent / 100);
      
      // Target square size with padding on both sides
      const targetSize = maxSide + (padding * 2);

      // Centering logic:
      // Start at original position, subtract half of the total expansion (padding + centering correction)
      let left = origLeft - padding - (targetSize - (maxSide === origWidth ? origWidth : maxSide)) / 2;
      let top = origTop - padding - (targetSize - (maxSide === origHeight ? origHeight : maxSide)) / 2;

      // Handle simple centering for square expansion:
      left = origLeft - (targetSize - origWidth) / 2;
      top = origTop - (targetSize - origHeight) / 2;

      // Boundary clamping: ensure we stay within image dimensions
      // If we hit a boundary, we might lose the perfect square unless we shrink the other side
      const finalLeft = Math.max(0, left);
      const finalTop = Math.max(0, top);

      // Adjust size if it exceeds right or bottom boundary
      let squareSize = targetSize;
      if (finalLeft + squareSize > img.width) {
        squareSize = img.width - finalLeft;
      }
      if (finalTop + squareSize > img.height) {
        squareSize = Math.min(squareSize, img.height - finalTop);
      }
      
      // Final pass to ensure squareness if we were clamped
      const finalSquareSize = Math.min(squareSize, img.width - finalLeft, img.height - finalTop);

      const canvas = document.createElement('canvas');
      canvas.width = finalSquareSize;
      canvas.height = finalSquareSize;
      const ctx = canvas.getContext('2d');
      
      if (!ctx) {
        reject(new Error('Failed to get canvas context'));
        return;
      }

      ctx.drawImage(img, finalLeft, finalTop, finalSquareSize, finalSquareSize, 0, 0, finalSquareSize, finalSquareSize);
      resolve(canvas.toDataURL('image/jpeg', 0.8));
    };
    img.onerror = (err) => reject(err);
  });
};
