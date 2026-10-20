import type React from 'react';
import { Camera } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../../components/ui/button';
import { useAppDialog } from '../../hooks/useAppDialog';
import { routes } from '../../routes';
import { capturePhoto, PHOTO_CAPTURE_FAILED_ALERT } from '../../utils/capturePhoto';
import { resizeImage } from '../../utils/imageUtils';
import type { CaptureLocationState } from './preview/types';

/**
 * The composer's camera, which starts a capture: it opens the camera, then the review with the
 * photo. On the phone it is an icon, and on the desktop a pill with its label.
 */
const CaptureButton: React.FC = () => {
  const navigate = useNavigate();
  const { dialogNode, showAlert } = useAppDialog();

  const handleStartCapture = async () => {
    try {
      // Keep capture in direct click path for mobile browser camera permissions.
      const file = await capturePhoto();
      if (!file) return;

      // Only the resized photo goes on, which the privacy check sees and the crops are cut from.
      const photoPreview = await resizeImage(file);
      const state: CaptureLocationState = { photoPreview };
      navigate(routes.capture, { state });
    } catch (err) {
      console.error('Capture start error:', err);
      void showAlert(PHOTO_CAPTURE_FAILED_ALERT);
    }
  };

  return (
    <>
      <Button
        type="button"
        variant="on-muted"
        onClick={handleStartCapture}
        data-test-id="home-add-item-button"
        className="w-11 px-0 lg:w-auto lg:px-4"
      >
        <Camera aria-hidden="true" />
        <span className="max-lg:sr-only">Add from a photo</span>
      </Button>
      {dialogNode}
    </>
  );
};

export default CaptureButton;
