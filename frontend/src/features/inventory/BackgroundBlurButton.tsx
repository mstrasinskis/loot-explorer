import type React from 'react';
import { Focus, LoaderCircle } from 'lucide-react';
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
  /** A round button with the icon alone, named by its label, primary once the photo is blurred. */
  iconOnly?: boolean;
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
  iconOnly = false,
  testId,
  className,
}) => {
  const label =
    status === 'blurring'
      ? 'Blurring…'
      : status === 'restoring'
        ? 'Restoring…'
        : isBlurred
          ? 'Restore original'
          : 'Blur background';
  const shared = {
    type: 'button' as const,
    'data-test-id': testId,
    disabled: disabled || status !== null,
    onClick: isBlurred ? onRestore : onBlur,
    className,
  };
  return iconOnly ? (
    <Button
      {...shared}
      variant={isBlurred ? 'default' : variant}
      size="icon"
      aria-label={label}
      title={label}
    >
      {status === null ? (
        <Focus aria-hidden="true" />
      ) : (
        <LoaderCircle
          aria-hidden="true"
          className="motion-safe:animate-spin motion-reduce:animate-pulse"
        />
      )}
    </Button>
  ) : (
    <Button {...shared} variant={variant} size="sm">
      <Focus aria-hidden="true" />
      {label}
    </Button>
  );
};

export default BackgroundBlurButton;
