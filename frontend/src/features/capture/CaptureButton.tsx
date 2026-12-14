import type React from 'react';
import { Camera } from 'lucide-react';
import { Button } from '../../components/ui/button';
import { useCaptureCamera } from './useCaptureCamera';

type CaptureButtonProps = {
  /** The composer's own by default; outlined, or heather as the main action, on a page. */
  variant?: 'on-muted' | 'outline' | 'heather';
  testId?: string;
};

/**
 * The camera, which starts a capture: it takes a photo or chooses up to ten, then opens the review
 * with them. On the phone it is an icon, and on the desktop a pill with its label. The composer has
 * it, and the catalog page.
 */
const CaptureButton: React.FC<CaptureButtonProps> = ({
  variant = 'on-muted',
  testId = 'home-add-item-button',
}) => {
  const { takePhotos, dialogNode } = useCaptureCamera();

  return (
    <>
      <Button
        type="button"
        variant={variant}
        onClick={() => void takePhotos()}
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
