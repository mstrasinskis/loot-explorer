import { useMatch, useNavigate } from 'react-router-dom';
import { useAppDialog } from '../../hooks/useAppDialog';
import { routes } from '../../routes';
import { capturePhoto, PHOTO_CAPTURE_FAILED_ALERT } from '../../utils/capturePhoto';
import { fileToDataUrl, resizeImage } from '../../utils/imageUtils';

/** What the page of Before you buy gets in `location.state`: the photo, resized and as taken. */
type BeforeYouBuyLocationState = { photoPreview: string; sourcePhoto: string };

/** The photo in `location.state`, or none when the page was opened by its URL. */
export const readBeforeYouBuyPhoto = (state: unknown): BeforeYouBuyLocationState | null => {
  const { photoPreview, sourcePhoto } = (state as Partial<BeforeYouBuyLocationState> | null) ?? {};
  return typeof photoPreview === 'string' && typeof sourcePhoto === 'string'
    ? { photoPreview, sourcePhoto }
    : null;
};

/**
 * The camera of Before you buy: `takePhoto` opens it, and with a photo, the feature's page on
 * it. A cancelled camera leaves the person where they were. On that page, the new photo takes the
 * old one's place in the history. Called in the click handler itself, so that the mobile browser
 * allows the camera.
 */
export const useBeforeYouBuyCamera = () => {
  const navigate = useNavigate();
  const onPage = useMatch(routes.beforeYouBuy) !== null;
  const { dialogNode, showAlert } = useAppDialog();

  const takePhoto = async () => {
    try {
      const file = await capturePhoto();
      if (!file) return;

      const sourcePhoto = await fileToDataUrl(file);
      const photoPreview = await resizeImage(sourcePhoto);
      const state: BeforeYouBuyLocationState = { photoPreview, sourcePhoto };
      navigate(routes.beforeYouBuy, { state, replace: onPage });
    } catch (error) {
      console.error('Before you buy capture error:', error);
      void showAlert(PHOTO_CAPTURE_FAILED_ALERT);
    }
  };

  return { takePhoto, dialogNode };
};
