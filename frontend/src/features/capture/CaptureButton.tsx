import type React from 'react';
import { Camera } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../../components/ui/button';
import { useAppDialog } from '../../hooks/useAppDialog';
import { routes } from '../../routes';
import { capturePhoto, PHOTO_CAPTURE_FAILED_ALERT } from '../../utils/capturePhoto';
import { fileToDataUrl, resizeImage } from '../../utils/imageUtils';
import type { CaptureLocationState } from './preview/types';

type CaptureButtonProps = {
  /** The composer's own by default; outlined, or heather as the main action, on a page. */
  variant?: 'on-muted' | 'outline' | 'heather';
  testId?: string;
};

/**
 * The camera, which starts a capture: it opens the camera, then the review with the photo. On the
 * phone it is an icon, and on the desktop a pill with its label. The composer has it, and the
 * catalog page.
 */
const CaptureButton: React.FC<CaptureButtonProps> = ({
  variant = 'on-muted',
  testId = 'home-add-item-button',
}) => {
  const navigate = useNavigate();
  const { dialogNode, showAlert } = useAppDialog();

  const handleStartCapture = async () => {
    try {
      // Keep capture in direct click path for mobile browser camera permissions.
      const file = await capturePhoto();
      if (!file) return;

      const sourcePhoto = await fileToDataUrl(file);
      const photoPreview = await resizeImage(sourcePhoto);
      const state: CaptureLocationState = { photoPreview, sourcePhoto };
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
        variant={variant}
        onClick={handleStartCapture}
        data-test-id={testId}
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
