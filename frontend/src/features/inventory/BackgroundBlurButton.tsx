import type React from 'react';
import { Focus } from 'lucide-react';
import { Button } from '../../components/ui/button';

/** What a photo's blur is doing: blurring, restoring the original, or nothing. */
export type BackgroundBlurStatus = 'blurring' | 'restoring' | null;

type BackgroundBlurButtonProps = {
  isBlurred: boolean;
  status: BackgroundBlurStatus;
  onBlur: () => void;
  onRestore: () => void;
  disabled?: boolean;
  /** `on-muted` over the photo, `ghost` among the editor's buttons. */
  variant: 'on-muted' | 'ghost';
  testId: string;
  className?: string;
};

/**
 * *Blur background*, or *Restore original* once the photo is blurred, which says what it does
 * while it runs: on the item's photo and in the photo's editor
 * (docs/adr/0044-background-blur-by-a-model-in-the-image.md).
 */
const BackgroundBlurButton: React.FC<BackgroundBlurButtonProps> = ({
  isBlurred,
  status,
  onBlur,
  onRestore,
  disabled = false,
  variant,
  testId,
  className,
}) => (
  <Button
    type="button"
    variant={variant}
    size="sm"
    data-test-id={testId}
    disabled={disabled || status !== null}
    onClick={isBlurred ? onRestore : onBlur}
    className={className}
  >
    <Focus aria-hidden="true" />
    {status === 'blurring'
      ? 'Blurring…'
      : status === 'restoring'
        ? 'Restoring…'
        : isBlurred
          ? 'Restore original'
          : 'Blur background'}
  </Button>
);

export default BackgroundBlurButton;
