import type React from 'react';
import { ArrowUp } from 'lucide-react';
import { cn } from '../../../lib/utils';
import { Button } from '../../../components/ui/button';

type CaptureFootBarProps = {
  onCancel: () => void;
  /** The main action, the screen's heather button. */
  action: { label: string; onClick: () => void; disabled?: boolean; testId?: string };
  /** Whether the page has scrolled far enough to offer the way back to its top, on the phone. */
  showScrollTop?: boolean;
  onScrollTop?: () => void;
  className?: string;
};

/**
 * The foot of the capture and of the photo of Before you buy: Cancel and the main action. On the
 * phone it sticks to the bottom of the screen, with the way back to the top above it once the page
 * has scrolled; on the desktop it closes the content.
 */
const CaptureFootBar: React.FC<CaptureFootBarProps> = ({
  onCancel,
  action,
  showScrollTop = false,
  onScrollTop,
  className,
}) => (
  <div
    className={cn(
      'sticky bottom-0 flex items-center gap-3 border-t border-border bg-background px-6 pt-3 pb-4 lg:static lg:border-t-0 lg:px-8 lg:pt-6 lg:pb-8',
      className,
    )}
  >
    {showScrollTop && (
      <Button
        type="button"
        variant="outline"
        size="icon"
        aria-label="Scroll to top"
        title="Scroll to top"
        onClick={onScrollTop}
        className="absolute right-6 bottom-full mb-3 motion-safe:animate-in motion-safe:fade-in lg:hidden"
      >
        <ArrowUp aria-hidden="true" />
      </Button>
    )}
    <Button type="button" variant="ghost" size="lg" onClick={onCancel}>
      Cancel
    </Button>
    <Button
      type="button"
      variant="heather"
      size="lg"
      onClick={action.onClick}
      disabled={action.disabled}
      data-test-id={action.testId}
      className="flex-1 lg:flex-none"
    >
      {action.label}
    </Button>
  </div>
);

export default CaptureFootBar;
