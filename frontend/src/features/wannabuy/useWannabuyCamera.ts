import { useMatch, useNavigate } from 'react-router-dom';
import { useAppDialog } from '../../hooks/useAppDialog';
import { routes } from '../../routes';
import { capturePhoto, PHOTO_CAPTURE_FAILED_ALERT } from '../../utils/capturePhoto';
import { fileToDataUrl, resizeImage } from '../../utils/imageUtils';

/** What the Wannabuy page gets in `location.state`: the photo, resized and as taken. */
type WannabuyLocationState = { photoPreview: string; sourcePhoto: string };

/** The photo in `location.state`, or none when the page was opened by its URL. */
export const readWannabuyPhoto = (state: unknown): WannabuyLocationState | null => {
  const { photoPreview, sourcePhoto } = (state as Partial<WannabuyLocationState> | null) ?? {};
  return typeof photoPreview === 'string' && typeof sourcePhoto === 'string'
    ? { photoPreview, sourcePhoto }
    : null;
};

/**
 * The camera of Wannabuy: `takePhoto` opens it, and with a photo, the Wannabuy page on it. A
 * cancelled camera leaves the person where they were. On the Wannabuy page, the new photo takes
 * the old one's place in the history. Called in the click handler itself, so that the mobile
 * browser allows the camera.
 */
export const useWannabuyCamera = () => {
  const navigate = useNavigate();
  const onPage = useMatch(routes.wannabuy) !== null;
  const { dialogNode, showAlert } = useAppDialog();

  const takePhoto = async () => {
    try {
      const file = await capturePhoto();
      if (!file) return;

      const sourcePhoto = await fileToDataUrl(file);
      const photoPreview = await resizeImage(sourcePhoto);
      const state: WannabuyLocationState = { photoPreview, sourcePhoto };
      navigate(routes.wannabuy, { state, replace: onPage });
    } catch (error) {
      console.error('Wannabuy capture error:', error);
      void showAlert(PHOTO_CAPTURE_FAILED_ALERT);
    }
  };

  return { takePhoto, dialogNode };
};
