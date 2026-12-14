import { useMatch, useNavigate } from 'react-router-dom';
import { useAppDialog } from '../../hooks/useAppDialog';
import { routes } from '../../routes';
import { photoFailureAlert, pickPhotos, readTakenPhoto } from '../../utils/capturePhoto';
import { MAX_PHOTOS, startPhotoBatch } from './photoBatch';
import type { CaptureLocationState } from './preview/types';

/**
 * The camera of the capture: `takePhotos` opens the phone's choice or the computer's file picker,
 * and with photos, the review on the first, the others waiting their turn. Of more than
 * `MAX_PHOTOS`, the first are kept and the person is told. A cancelled picker leaves the person
 * where they were. On the review's own page, the new photos take its entry. Called in the click
 * handler itself, so that the mobile browser allows the camera.
 */
export const useCaptureCamera = () => {
  const navigate = useNavigate();
  const onPage = useMatch(routes.capture) !== null;
  const { dialogNode, showAlert } = useAppDialog();

  const takePhotos = async () => {
    try {
      const chosen = await pickPhotos({ multiple: true });
      if (chosen.length === 0) return;

      const files = chosen.slice(0, MAX_PHOTOS);
      if (chosen.length > files.length) {
        await showAlert({
          title: `Up to ${MAX_PHOTOS} photos at a time`,
          message: `You chose ${chosen.length} photos. The first ${MAX_PHOTOS} will be reviewed; add the other ${chosen.length - files.length} afterwards.`,
        });
      }
      const state: CaptureLocationState = {
        photoPreview: await readTakenPhoto(files[0]),
        batchId: files.length > 1 ? startPhotoBatch(files) : undefined,
      };
      navigate(routes.capture, { state, replace: onPage });
    } catch (error) {
      console.error('Capture start error:', error);
      void showAlert(photoFailureAlert(error));
    }
  };

  return { takePhotos, dialogNode };
};
