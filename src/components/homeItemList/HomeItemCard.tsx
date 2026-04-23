import type React from 'react'
import type { Item } from '../../db'
import { getItemSizeDisplayName } from '../../itemSize'
import { formatItemPurchasePrice } from '../../itemPresent'
import ColorSwatch from '../ColorSwatch'
import ItemTagChip from '../ItemTagChip'
import PresentBadge from '../PresentBadge'
import { formatHomePurchaseDate, getHomeThumbnailScale } from './homeItemListUtils'

type HomeItemCardProps = {
  item: Item
  itemPhoto?: string
  isCompactHomeView: boolean
  realMonthlyCost: number
  onOpen: (id: string) => void
  onDelete: (id: string) => void
}

const HomeItemCard: React.FC<HomeItemCardProps> = ({
  item,
  itemPhoto,
  isCompactHomeView,
  realMonthlyCost,
  onOpen,
  onDelete,
}) => {
  const thumbnailScale = getHomeThumbnailScale(item.size)
  const thumbnailDimension = `${thumbnailScale * 100}%`
  const detailChips = [
    { key: `size-${item.id}`, label: item.size ? getItemSizeDisplayName(item.size) : 'N/A', testId: `item-size-${item.id}` },
    { key: `material-${item.id}`, label: item.material || 'N/A' },
    { key: `weight-${item.id}`, label: item.weight ? `${item.weight} kg` : 'N/A', testId: `item-weight-${item.id}` },
  ]

  return (
    <div
      onClick={() => onOpen(item.id)}
      data-test-id={`item-card-${item.id}`}
      className={`group relative overflow-hidden rounded-2xl border border-slate-100 bg-white shadow-sm transition-all duration-300 cursor-pointer active:scale-95 hover:shadow-md dark:border-slate-800 dark:bg-slate-900 ${isCompactHomeView ? 'p-2' : ''}`}
    >
      {item.isPresent && (
        <PresentBadge
          testId={`item-present-badge-${item.id}`}
          className={isCompactHomeView ? 'left-2 top-2 h-8 w-8' : 'left-3 top-3'}
        />
      )}
      <div className={isCompactHomeView ? 'aspect-square relative overflow-hidden p-1' : 'aspect-square relative overflow-hidden p-2'}>
        <div className="w-full h-full flex items-center justify-center">
          <div
            className="relative rounded-full overflow-hidden"
            style={{ width: thumbnailDimension, height: thumbnailDimension }}
          >
            {itemPhoto ? (
              <img
                data-test-id={`item-thumbnail-${item.id}`}
                src={itemPhoto}
                alt={item.name}
                className="w-full h-full object-cover rounded-full group-hover:scale-105 transition-transform duration-500"
              />
            ) : (
              <div className="flex h-full w-full items-center justify-center rounded-full bg-slate-200 text-slate-300 dark:bg-slate-800 dark:text-slate-500">
                <span className="text-4xl">📦</span>
              </div>
            )}
          </div>
        </div>
        <button
          onClick={(event) => {
            event.stopPropagation()
            onDelete(item.id)
          }}
          className="absolute top-2 right-2 rounded-full bg-white/90 p-2 shadow-sm opacity-0 transition-all duration-200 group-hover:opacity-100 hover:bg-red-500 hover:text-white dark:bg-slate-900/90 dark:text-slate-300"
        >
          <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>
      <div className={isCompactHomeView ? 'px-1.5 pb-1.5 pt-2 space-y-1.5' : 'p-3 space-y-2'}>
        <div className="flex items-center gap-2">
          <ColorSwatch
            color={item.color}
            testId={`item-color-${item.id}`}
            className={isCompactHomeView ? 'h-3 w-3 shrink-0' : 'h-3.5 w-3.5 shrink-0'}
          />
          <h3 data-test-id={`item-name-${item.id}`} className="theme-heading min-w-0 truncate text-sm font-bold">
            {item.name}
          </h3>
        </div>
        {!isCompactHomeView && (
          <>
            {item.description && (
              <p data-test-id={`item-description-${item.id}`} className="theme-muted-text line-clamp-2 text-[11px] leading-snug">
                {item.description}
              </p>
            )}

            <div className="flex flex-wrap gap-1">
              {item.tags.map((tag) => (
                <ItemTagChip key={tag} tag={tag} />
              ))}
            </div>

            <div className="flex flex-wrap gap-1.5">
              {detailChips.map((chip) => (
                <span
                  key={chip.key}
                  data-test-id={chip.testId}
                  className="max-w-full rounded-md bg-slate-500 px-2 py-1 text-[10px] font-semibold text-slate-100 dark:bg-slate-700 dark:text-slate-200"
                >
                  {chip.label}
                </span>
              ))}
            </div>

            <div className="theme-subtle-text flex flex-wrap gap-x-3 gap-y-1 border-t border-slate-50 pt-2 text-[10px] font-medium dark:border-slate-800">
              <span>{formatHomePurchaseDate(item.purchaseDate)}</span>
              <span data-test-id={`item-price-${item.id}`} className="text-slate-600 dark:text-slate-300">
                {formatItemPurchasePrice(item.purchasePrice || 0, item.isPresent === true)}
              </span>
              {!item.isPresent && (
                <span data-test-id={`item-monthly-cost-${item.id}`} className="text-slate-600 dark:text-slate-300">
                  ${realMonthlyCost.toFixed(2)}/mo
                </span>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  )
}

export default HomeItemCard
