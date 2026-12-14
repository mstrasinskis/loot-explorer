import { apiRequestBlob } from '../../api/client';
import { dataUrlToBlob, fileToDataUrl, type PhotoBox } from '../../utils/imageUtils';

/**
 * A pending item's photo with its background blurred, as a data URL, of the same type. Given the
 * item's box within the photo, only what the model finds inside it stays sharp. The server stores
 * neither photo: the review keeps both until it saves the item. A photo of nothing that the model
 * finds gets `nothing_found` (docs/adr/0044-background-blur-by-a-model-in-the-image.md).
 */
export const blurPhoto = async (
  photo: string,
  box: PhotoBox | null,
  signal?: AbortSignal,
): Promise<string> => {
  const form = new FormData();
  form.append('image', dataUrlToBlob(photo));
  for (const side of box ?? []) form.append('box', side.toFixed(1));
  const blurred = await apiRequestBlob('/api/background-blur', {
    method: 'POST',
    body: form,
    signal,
  });
  return fileToDataUrl(blurred);
};
