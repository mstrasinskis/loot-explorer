import type React from 'react'
import { formatCurrencty } from '../../../utils/aiUtils'
import { getDetectionBoxStyle, getItemIndexBadgeStyle, ITEM_BADGE_CORNER_TRANSLATE } from './capturePreviewUtils'
import type { PendingItem } from './types'
import { Button } from '../../ui/button'

type CapturePhotoOverlayProps = {
  photoPreview: string
  pendingItems: PendingItem[]
  totalTokens: number
  totalCostCents: number
  onToggleIgnore: (id: string) => void
}

const CapturePhotoOverlay: React.FC<CapturePhotoOverlayProps> = ({
  photoPreview,
  pendingItems,
  totalTokens,
  totalCostCents,
  onToggleIgnore,
}) => {
  return (
    <div className="relative rounded-3xl overflow-hidden border-4 border-white shadow-xl bg-slate-900 w-fit max-w-full mx-auto">
      <img src={photoPreview} alt="Original" className="block max-h-screen max-w-full w-auto h-auto" />
      <div className="absolute inset-0 pointer-events-none" data-test-id="capture-photo-overlay">
        {pendingItems.map((item, index) => (
          <div
            key={item.id}
            data-test-id={`capture-photo-overlay-item-${index + 1}`}
            className={`absolute rounded-sm border-2 border-dashed ${item.ignored ? 'border-slate-300/70 opacity-40' : 'border-white/90'} bg-black/10`}
            style={getDetectionBoxStyle(item.box_2d)}
          >
            <Button type="button"
              variant="ghost"
              data-test-id={`capture-photo-overlay-number-${index + 1}`}
              aria-label={`${item.ignored ? 'Keep' : 'Ignore'} item ${index + 1}`}
              title={`${item.ignored ? 'Keep' : 'Ignore'} item ${index + 1}`}
              onClick={(event) => {
                event.stopPropagation()
                onToggleIgnore(item.id)
              }}
              className="pointer-events-auto absolute left-0 top-0 z-10 flex h-8 w-8 items-center justify-center rounded-full border-2 text-[11px] font-black shadow-lg shadow-black/10 transition-transform active:scale-95"
              style={{
                ...getItemIndexBadgeStyle(item.color),
                transform: ITEM_BADGE_CORNER_TRANSLATE,
              }}
            >
              {index + 1}
            </Button>
          </div>
        ))}
      </div>
      <div className="absolute bottom-4 left-4 bg-black/40 backdrop-blur-md px-4 py-2 rounded-full text-white text-[8px] uppercase tracking-widest">
        <div>Tokens used: {totalTokens}</div>
        <div data-test-id="capture-total-cost">Price: {formatCurrencty(totalCostCents)}</div>
      </div>
    </div>
  )
}

export default CapturePhotoOverlay
