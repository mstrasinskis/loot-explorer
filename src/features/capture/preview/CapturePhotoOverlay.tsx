import type React from 'react';
import { CheckIcon, XMarkIcon } from '@heroicons/react/24/solid';
import { TriangleAlertIcon } from 'lucide-react';
import { formatCurrencty } from '../../../utils/aiUtils';
import { getDetectionBoxStyle } from './capturePreviewUtils';
import type { PendingItem } from './types';

type CapturePhotoOverlayProps = {
  photoPreview: string;
  pendingItems: PendingItem[];
  similarItemIds: ReadonlySet<string>;
  totalTokens: number;
  totalCostCents: number;
  onScrollToItem: (id: string) => void;
};

const CapturePhotoOverlay: React.FC<CapturePhotoOverlayProps> = ({
  photoPreview,
  pendingItems,
  similarItemIds,
  totalTokens,
  totalCostCents,
  onScrollToItem,
}) => {
  return (
    <div className="relative rounded-3xl overflow-hidden border-4 border-white shadow-xl bg-slate-900 w-fit max-w-full mx-auto">
      <img
        src={photoPreview}
        alt="Original"
        className="block max-h-screen max-w-full w-auto h-auto"
      />
      <div className="absolute inset-0" data-test-id="capture-photo-overlay">
        {pendingItems.map((item, index) => (
          <button
            key={item.id}
            type="button"
            data-test-id={`capture-photo-overlay-item-${index + 1}`}
            aria-label={`Scroll to item ${index + 1}`}
            onClick={(event) => {
              event.stopPropagation();
              onScrollToItem(item.id);
            }}
            className="pointer-events-auto absolute flex items-center justify-center rounded-sm border-2 border-dashed border-white/40 bg-black/5 transition-opacity active:opacity-70"
            style={getDetectionBoxStyle(item.box_2d)}
          >
            {item.ignored ? (
              <XMarkIcon className="h-6 w-6 text-red-500 drop-shadow" />
            ) : similarItemIds.has(item.id) ? (
              <TriangleAlertIcon className="h-6 w-6 text-amber-400 drop-shadow" />
            ) : (
              <CheckIcon className="h-6 w-6 text-green-400 drop-shadow" />
            )}
          </button>
        ))}
      </div>
      <div className="absolute bottom-4 left-4 bg-black/40 backdrop-blur-md px-4 py-2 rounded-full text-white text-[8px] uppercase tracking-widest">
        <div>Tokens used: {totalTokens}</div>
        <div data-test-id="capture-total-cost">Price: {formatCurrencty(totalCostCents)}</div>
      </div>
    </div>
  );
};

export default CapturePhotoOverlay;
