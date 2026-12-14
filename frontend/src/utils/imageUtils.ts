const BASE64_DATA_URL_PATTERN = /^data:([^;,]+);base64,(.*)$/;

/** An image that the browser could not load or decode, such as a picked file that is no image. */
export class UnreadableImageError extends Error {
  constructor() {
    super('The browser could not load or decode the image.');
    this.name = 'UnreadableImageError';
  }
}

// A data URL, or the address of a stored photo, which is the page's own origin, so the canvas
// that draws it can still be read.
const loadImage = (src: string): Promise<HTMLImageElement> => {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.src = src;
    img.onload = () => resolve(img);
    img.onerror = () => reject(new UnreadableImageError());
  });
};

/** A box on a photo, `[ymin, xmin, ymax, xmax]` from 0 to 1000, as recognition gives it. */
export type PhotoBox = [number, number, number, number];

/** The size of an image in pixels, as it shows. */
export const imageSize = async (src: string): Promise<{ width: number; height: number }> => {
  const img = await loadImage(src);
  return { width: img.naturalWidth, height: img.naturalHeight };
};

/**
 * The item's box within the square that `cropImage()` cuts around it from a photo of `width` by
 * `height` pixels: in its middle, with the padding around it. Null for a box without an area.
 */
export const boxInCrop = (
  box_2d: PhotoBox,
  width: number,
  height: number,
  extraPaddingPercent: number = 20,
): PhotoBox | null => {
  const [ymin, xmin, ymax, xmax] = box_2d;
  const boxWidth = ((xmax - xmin) / 1000) * width;
  const boxHeight = ((ymax - ymin) / 1000) * height;
  const side = Math.max(boxWidth, boxHeight) * (1 + (2 * extraPaddingPercent) / 100);
  if (!(side > 0)) return null;
  // At least a unit of the scale on each side of the middle, so that each min stays below its max.
  const halfWidth = Math.max(1, (boxWidth / side) * 500);
  const halfHeight = Math.max(1, (boxHeight / side) * 500);
  return [500 - halfHeight, 500 - halfWidth, 500 + halfHeight, 500 + halfWidth];
};

/** A box on a photo, after `rotateImage()` turns the photo by `quarterTurns`, clockwise. */
export const rotateBox = (box: PhotoBox, quarterTurns: number): PhotoBox => {
  const [ymin, xmin, ymax, xmax] = box;
  switch (((quarterTurns % 4) + 4) % 4) {
    case 1:
      return [xmin, 1000 - ymax, xmax, 1000 - ymin];
    case 2:
      return [1000 - ymax, 1000 - xmax, 1000 - ymin, 1000 - xmin];
    case 3:
      return [1000 - xmax, ymin, 1000 - xmin, ymax];
    default:
      return box;
  }
};

/**
 * Converts a file/blob to a base64 data URL.
 */
export const fileToDataUrl = (file: File | Blob): Promise<string> => {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.readAsDataURL(file);
    reader.onload = (event) => resolve(event.target?.result as string);
    reader.onerror = (err) => reject(err);
  });
};

/**
 * Converts a base64 data URL to a Blob of the same type.
 */
export const dataUrlToBlob = (dataUrl: string): Blob => {
  const match = BASE64_DATA_URL_PATTERN.exec(dataUrl);
  if (!match) {
    throw new Error('Expected a base64 data URL.');
  }

  const [, mimeType, data] = match;
  const binary = atob(data);
  const bytes = Uint8Array.from(binary, (character) => character.charCodeAt(0));
  return new Blob([bytes], { type: mimeType });
};

/**
 * Resizes a base64 image or Blob to a maximum dimension.
 * Returns an optimized base64 string.
 */
// The longer side of a resized photo, in pixels: the photos for recognition, the cropped photos of
// the recognized items and an edited photo all take this default.
const MAX_IMAGE_SIZE = 1024;

export const resizeImage = async (
  source: File | Blob | string,
  maxSize: number = MAX_IMAGE_SIZE,
): Promise<string> => {
  const dataUrl = typeof source === 'string' ? source : await fileToDataUrl(source);
  const img = await loadImage(dataUrl);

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
 * Rotates an image, a base64 data URL or a stored photo's address, by 90-degree turns, into a
 * base64 JPEG.
 * Positive quarter turns rotate clockwise, negative rotate counterclockwise.
 */
export const rotateImage = async (source: string, quarterTurns: number): Promise<string> => {
  const normalizedQuarterTurns = ((quarterTurns % 4) + 4) % 4;
  if (normalizedQuarterTurns === 0) {
    return source;
  }

  const img = await loadImage(source);
  const canvas = document.createElement('canvas');
  const isQuarterRotation = normalizedQuarterTurns % 2 === 1;
  canvas.width = isQuarterRotation ? img.height : img.width;
  canvas.height = isQuarterRotation ? img.width : img.height;

  const ctx = canvas.getContext('2d');
  if (!ctx) {
    throw new Error('Failed to get canvas context');
  }

  switch (normalizedQuarterTurns) {
    case 1:
      ctx.translate(canvas.width, 0);
      ctx.rotate(Math.PI / 2);
      break;
    case 2:
      ctx.translate(canvas.width, canvas.height);
      ctx.rotate(Math.PI);
      break;
    case 3:
      ctx.translate(0, canvas.height);
      ctx.rotate((Math.PI * 3) / 2);
      break;
    default:
      break;
  }

  ctx.drawImage(img, 0, 0);
  return canvas.toDataURL('image/jpeg', 0.8);
};

/**
 * Crops an image based on normalized 0-1000 coordinates [ymin, xmin, ymax, xmax].
 * Ensures the output is always a square by expanding the smaller dimension.
 * @param base64 - Original image base64
 * @param box_2d - Normalized coordinates from the recognition model
 * @param extraPaddingPercent - Percentage of the max dimension to add as padding to all sides (default: 20)
 */
export const cropImage = (
  base64: string,
  box_2d: [number, number, number, number],
  extraPaddingPercent: number = 20,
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

      // Keep the detected item centered in a square crop.
      const maxSide = Math.max(origWidth, origHeight);
      const padding = maxSide * (extraPaddingPercent / 100);
      const targetSize = maxSide + padding * 2;

      const centerX = origLeft + origWidth / 2;
      const centerY = origTop + origHeight / 2;
      const rawCropLeft = centerX - targetSize / 2;
      const rawCropTop = centerY - targetSize / 2;
      const rawCropRight = rawCropLeft + targetSize;
      const rawCropBottom = rawCropTop + targetSize;

      const extendLeft = Math.max(0, Math.ceil(-rawCropLeft));
      const extendTop = Math.max(0, Math.ceil(-rawCropTop));
      const extendRight = Math.max(0, Math.ceil(rawCropRight - img.width));
      const extendBottom = Math.max(0, Math.ceil(rawCropBottom - img.height));

      const expandedWidth = img.width + extendLeft + extendRight;
      const expandedHeight = img.height + extendTop + extendBottom;
      const expandedCanvas = document.createElement('canvas');
      expandedCanvas.width = Math.max(1, Math.ceil(expandedWidth));
      expandedCanvas.height = Math.max(1, Math.ceil(expandedHeight));
      const expandedCtx = expandedCanvas.getContext('2d');

      if (!expandedCtx) {
        reject(new Error('Failed to get canvas context'));
        return;
      }

      // Fill the expanded canvas with mirrored duplicates of the original image.
      // This compensates missing space when the object is close to the image edges.
      const minTileX = Math.floor(-extendLeft / img.width);
      const maxTileX = Math.ceil((expandedCanvas.width - extendLeft) / img.width) - 1;
      const minTileY = Math.floor(-extendTop / img.height);
      const maxTileY = Math.ceil((expandedCanvas.height - extendTop) / img.height) - 1;

      for (let tileY = minTileY; tileY <= maxTileY; tileY++) {
        for (let tileX = minTileX; tileX <= maxTileX; tileX++) {
          const drawX = extendLeft + tileX * img.width;
          const drawY = extendTop + tileY * img.height;
          const flipX = Math.abs(tileX) % 2 === 1;
          const flipY = Math.abs(tileY) % 2 === 1;

          expandedCtx.save();
          expandedCtx.translate(drawX + (flipX ? img.width : 0), drawY + (flipY ? img.height : 0));
          expandedCtx.scale(flipX ? -1 : 1, flipY ? -1 : 1);
          expandedCtx.drawImage(img, 0, 0);
          expandedCtx.restore();
        }
      }

      const sourceX = rawCropLeft + extendLeft;
      const sourceY = rawCropTop + extendTop;
      const outputSize = Math.max(1, Math.round(targetSize));
      const finalSourceX = Math.max(0, Math.min(sourceX, expandedCanvas.width - targetSize));
      const finalSourceY = Math.max(0, Math.min(sourceY, expandedCanvas.height - targetSize));

      const canvas = document.createElement('canvas');
      canvas.width = outputSize;
      canvas.height = outputSize;
      const ctx = canvas.getContext('2d');

      if (!ctx) {
        reject(new Error('Failed to get canvas context'));
        return;
      }

      ctx.drawImage(
        expandedCanvas,
        finalSourceX,
        finalSourceY,
        targetSize,
        targetSize,
        0,
        0,
        outputSize,
        outputSize,
      );
      resolve(canvas.toDataURL('image/jpeg', 0.8));
    };
    img.onerror = (err) => reject(err);
  });
};
