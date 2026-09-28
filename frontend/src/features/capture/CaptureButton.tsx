import type React from 'react';
import { Plus } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { Button } from '../../components/ui/button';
import { useAppDialog } from '../../hooks/useAppDialog';
import { useCamera } from '../../hooks/useCamera';
import { useNetworkStatus } from '../../hooks/useNetworkStatus';
import { routes } from '../../routes';
import { fileToDataUrl, resizeImage } from '../../utils/imageUtils';
import type { CaptureLocationState } from './preview/types';

/** The "+" that starts a capture: it opens the camera, then the review with the photo. */
const CaptureButton: React.FC = () => {
  const navigate = useNavigate();
  const { capturePhoto } = useCamera();
  const { dialogNode, showAlert } = useAppDialog();
  const isOnline = useNetworkStatus();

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
      void showAlert({
        title: 'Photo capture failed',
        message: 'The camera could not provide a photo. Please try again.',
        variant: 'danger',
      });
    }
  };

  return (
    <>
      <Button
        type="button"
        onClick={handleStartCapture}
        disabled={!isOnline}
        data-test-id="home-add-item-button"
        title="Add Item"
        aria-label="Add Item"
        size="icon"
        className="rounded-full"
      >
        <Plus aria-hidden="true" />
      </Button>
      {dialogNode}
    </>
  );
};

export default CaptureButton;
