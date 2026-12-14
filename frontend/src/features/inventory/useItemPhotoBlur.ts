import React from 'react';
import { userMessage } from '../../api/errors';
import { itemPictureUrl } from '../../item/itemApi';
import { useBlurItemPhoto, useRestoreItemPhoto } from '../../item/itemQueries';
import type { BackgroundBlurStatus } from './BackgroundBlurButton';

const NOTHING_FOUND_MESSAGE = "Couldn't find the item on the photo.";
const BLUR_FAILED_MESSAGE = "Couldn't blur the background.";
/** The text of `out_of_memory`: the system stopped the model, as Linux does when the memory runs out. */
export const OUT_OF_MEMORY_MESSAGE =
  'The server ran out of memory while blurring. Its owner can give it more memory or set a smaller blur model.';
const RESTORE_FAILED_MESSAGE = "Couldn't restore the original photo.";

type PhotoBlurRun = {
  status: Exclude<BackgroundBlurStatus, null>;
  /** The photo before the run, which the editor keeps until the card has loaded the new one. */
  from: string;
};

/**
 * The blur of a stored item's photo on its card and in its editor: *Blur background* and *Restore
 * original*, what each is doing, and what went wrong
 * (docs/adr/0044-background-blur-by-a-model-in-the-image.md). `loadedPhoto` is the photo's
 * address once the card has loaded it, else empty. A run holds until the card has loaded the photo
 * of its answer, or could not, and `heldPhoto` is the photo before it until then.
 */
export const useItemPhotoBlur = (itemId: string, loadedPhoto: string, photoFailed: boolean) => {
  const { mutateAsync: blurItemPhoto } = useBlurItemPhoto();
  const { mutateAsync: restoreItemPhoto } = useRestoreItemPhoto();
  const [run, setRun] = React.useState<PhotoBlurRun | null>(null);
  const [answered, setAnswered] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (run && answered && ((loadedPhoto !== '' && loadedPhoto !== run.from) || photoFailed)) {
      setRun(null);
    }
  }, [run, answered, loadedPhoto, photoFailed]);

  const start = async (status: PhotoBlurRun['status']) => {
    setError(null);
    setAnswered(false);
    setRun({ status, from: loadedPhoto });
    try {
      const item = await (status === 'blurring' ? blurItemPhoto(itemId) : restoreItemPhoto(itemId));
      const photo = item.photoVersion && itemPictureUrl('photo', itemId, item.photoVersion);
      // An answer with the photo as it was, or with none, has nothing to load.
      if (!photo || photo === loadedPhoto) setRun(null);
      else setAnswered(true);
    } catch (failure) {
      console.error('Background blur error:', failure);
      setRun(null);
      setError(
        status === 'blurring'
          ? userMessage(failure, BLUR_FAILED_MESSAGE, {
              nothing_found: NOTHING_FOUND_MESSAGE,
              out_of_memory: OUT_OF_MEMORY_MESSAGE,
            })
          : userMessage(failure, RESTORE_FAILED_MESSAGE),
      );
    }
  };

  return {
    status: run?.status ?? null,
    error,
    heldPhoto: run?.from ?? '',
    blur: () => void start('blurring'),
    restore: () => void start('restoring'),
  };
};
