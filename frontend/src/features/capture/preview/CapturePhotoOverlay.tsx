import type React from 'react';
import { cn } from '../../../lib/utils';
import { formatAiCost } from '../../../utils/aiUtils';
import { getDetectionCenterStyle } from './capturePreviewUtils';
import type { PendingItem } from './types';

type CapturePhotoOverlayProps = {
  photoPreview: string;
  pendingItems: PendingItem[];
  /** The items that may be stored already, whose markers stand out. */
  similarItemIds: ReadonlySet<string>;
  /** The recognition's price, or none while it runs, after it failed, or with the costs hidden. */
  totalCostCents: number | null;
  /** The privacy check's price, shown before the recognition's. */
  privacyCostCents: number | null;
  onScrollToItem: (id: string) => void;
};

/**
 * The photo with a marker on each recognized item, which scrolls to its row: a dot on a kept item,
 * a ring on a skipped one, and a larger dot on one that may be stored already. The price of the
 * privacy check and of the recognition are under it, each its own figure.
 */
const CapturePhotoOverlay: React.FC<CapturePhotoOverlayProps> = ({
  photoPreview,
  pendingItems,
  similarItemIds,
  totalCostCents,
  privacyCostCents,
  onScrollToItem,
}) => (
  <div className="flex w-fit max-w-full flex-col gap-2">
    <div className="relative overflow-hidden rounded-3xl">
      <img
        src={photoPreview}
        alt="The things to review"
        className="block h-auto max-h-128 w-auto max-w-full"
      />
      <div className="absolute inset-0" data-test-id="capture-photo-overlay">
        {pendingItems.map((item, index) => (
          <button
            key={item.id}
            type="button"
            data-test-id={`capture-photo-overlay-item-${index + 1}`}
            aria-label={`Show ${item.name} in the list`}
            onClick={() => onScrollToItem(item.id)}
            className="group absolute flex size-11 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full"
            style={getDetectionCenterStyle(item.box_2d)}
          >
            <span
              aria-hidden="true"
              className={cn(
                'rounded-full motion-safe:transition-transform motion-safe:duration-150 motion-safe:group-hover:scale-125',
                similarItemIds.has(item.id)
                  ? 'size-6 border-4 border-marker bg-marker-foreground'
                  : item.ignored
                    ? 'size-3 border-2 border-marker ring-1 ring-marker-foreground'
                    : 'size-3 border border-marker-foreground bg-marker',
              )}
            />
          </button>
        ))}
      </div>
    </div>
    {totalCostCents !== null && (
      <p data-test-id="capture-total-cost" className="text-right text-sm text-muted-foreground">
        {privacyCostCents !== null && `Privacy check ${formatAiCost(privacyCostCents)} · `}
        Recognized for {formatAiCost(totalCostCents)}
      </p>
    )}
  </div>
);

export default CapturePhotoOverlay;
