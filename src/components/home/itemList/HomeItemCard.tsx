import type React from 'react'
import { PauseIcon, PlayIcon } from '@heroicons/react/24/solid'
import { XIcon } from 'lucide-react'
import { getAnnualUsageFrequencyLabel } from '../../../annualUsageFrequency'
import type { Item } from '../../../db'
import { getItemColorSwatchStyle } from '../../../itemColor'
import { getItemSizeDisplayName } from '../../../itemSize'
import { formatItemPurchasePrice } from '../../../itemPresent'
import ColorSwatch from '../../item/ColorSwatch'
import ItemTagChip from '../../item/ItemTagChip'
import PresentBadge from '../../item/PresentBadge'
import ContainerBadge from '../../item/ContainerBadge'
import { formatHomePurchaseDate, getHomeThumbnailScale } from './homeItemListUtils'
import { normalizeAnnualUpkeep } from '../../../utils/itemCostUtils'
import { isUsagePaused } from '../../../usageHistory'
import { Button } from '../../ui/button'
import { Card, CardContent } from '../../ui/card'

type HomeItemCardProps = {
  item: Item
  itemPhoto?: string
  isCompactHomeView: boolean
  realMonthlyCost: number
  costPerUse: number
  onOpen: (id: string) => void
  onToggleUsagePaused: (id: string) => void
  onDelete: (id: string) => void
}

const HomeItemCard: React.FC<HomeItemCardProps> = ({
  item,
  itemPhoto,
  isCompactHomeView,
  realMonthlyCost,
  costPerUse,
  onOpen,
  onToggleUsagePaused,
  onDelete,
}) => {
  const thumbnailScale = getHomeThumbnailScale(item.size)
  const thumbnailDimension = `${thumbnailScale * 100}%`
  const compactCircleStyle = isCompactHomeView ? getItemColorSwatchStyle(item.color) : undefined
  const annualUpkeep = normalizeAnnualUpkeep(item.annualUpkeep)
  const isPaused = isUsagePaused(item.usageHistory)
  const containerBadgeClassName = isCompactHomeView
    ? 'left-2 top-2 h-8 w-8'
    : item.isPresent
      ? 'left-14 top-3'
      : 'left-3 top-3'
  const detailChips = [
    { key: `size-${item.id}`, label: item.size ? getItemSizeDisplayName(item.size) : 'N/A', testId: `item-size-${item.id}` },
    { key: `material-${item.id}`, label: item.material || 'N/A' },
    { key: `weight-${item.id}`, label: item.weight ? `${item.weight} kg` : 'N/A', testId: `item-weight-${item.id}` },
    {
      key: `annual-usage-frequency-${item.id}`,
      label: getAnnualUsageFrequencyLabel(item.annualUsageFrequency),
      testId: `item-annual-usage-frequency-${item.id}`,
    },
  ]

  return (
    <Card
      onClick={() => onOpen(item.id)}
      data-test-id={`item-card-${item.id}`}
      className={`group relative cursor-pointer transition-all duration-300 active:scale-95 ${
        isCompactHomeView
          ? 'border-0 bg-transparent py-0 shadow-none'
          : 'overflow-hidden rounded-2xl border border-slate-100 bg-white py-0 shadow-sm hover:shadow-md dark:border-slate-800 dark:bg-slate-900'
      } ${isPaused ? 'opacity-55' : ''}`}
    >
      {item.isPresent && !isCompactHomeView && (
        <PresentBadge
          testId={`item-present-badge-${item.id}`}
          className={isCompactHomeView ? 'left-2 top-2 h-8 w-8' : 'left-3 top-3'}
        />
      )}
      {item.isContainer && (
        <ContainerBadge
          testId={`item-container-badge-${item.id}`}
          className={containerBadgeClassName}
        />
      )}
      <div className={isCompactHomeView ? 'aspect-square relative' : 'aspect-square relative overflow-hidden p-2'}>
        <div className="w-full h-full flex items-center justify-center">
          <div className={`relative h-full w-full overflow-hidden rounded-full flex items-center justify-center ${
            isCompactHomeView ? 'shadow-lg' : ''
          }`}>
            <div
              className={isCompactHomeView ? 'h-full w-full rounded-full' : 'h-full w-full rounded-full bg-slate-200 dark:bg-slate-800'}
              style={compactCircleStyle}
            />
            <div
              className="absolute inset-0 m-auto overflow-hidden rounded-full"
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
                <div className="flex h-full w-full items-center justify-center rounded-full bg-slate-300 text-slate-500 dark:bg-slate-700 dark:text-slate-300">
                  <span className="text-4xl">📦</span>
                </div>
              )}
            </div>
            {isCompactHomeView && (
              <div className="pointer-events-none absolute inset-x-0 bottom-0 flex min-h-[35%] items-start justify-center bg-slate-950/55 px-6 py-2 text-center dark:bg-slate-950/65">
                <h3
                  data-test-id={`item-name-${item.id}`}
                  className="line-clamp-2 text-xs font-bold leading-tight text-white"
                >
                  {item.name}
                </h3>
              </div>
            )}
            {isPaused && (
              <div data-test-id={`item-paused-overlay-${item.id}`} className="pointer-events-none absolute inset-0 flex items-center justify-center rounded-full bg-slate-950/30 text-white">
                <PauseIcon className="h-12 w-12 drop-shadow-lg" aria-hidden="true" />
              </div>
            )}
          </div>
        </div>
        <Button
          type="button"
          variant="outline"
          data-test-id={`item-toggle-usage-${item.id}`}
          aria-label={isPaused ? 'Resume usage' : 'Pause usage'}
          title={isPaused ? 'Resume usage' : 'Pause usage'}
          onClick={(event) => {
            event.stopPropagation()
            onToggleUsagePaused(item.id)
          }}
          className="absolute right-2 top-2 z-20 flex h-9 w-9 items-center justify-center rounded-full bg-white/95 text-slate-700 shadow-sm transition hover:bg-slate-100 dark:bg-slate-950/90 dark:text-slate-100 dark:hover:bg-slate-900"
        >
          {isPaused ? <PlayIcon className="h-4 w-4" aria-hidden="true" /> : <PauseIcon className="h-4 w-4" aria-hidden="true" />}
        </Button>
        {!isCompactHomeView && (
          <Button
            type="button"
            variant="ghost"
            onClick={(event) => {
              event.stopPropagation()
              onDelete(item.id)
            }}
            className="absolute right-12 top-2 rounded-full bg-white/90 p-2 shadow-sm opacity-0 transition-all duration-200 group-hover:opacity-100 hover:bg-red-500 hover:text-white dark:bg-slate-900/90 dark:text-slate-300"
          >
            <XIcon className="h-4 w-4" aria-hidden="true" />
          </Button>
        )}
      </div>
      {!isCompactHomeView && (
        <CardContent className="space-y-2 p-3">
          <div className="flex items-center gap-2">
            <ColorSwatch
              color={item.color}
              testId={`item-color-${item.id}`}
              className="h-3.5 w-3.5 shrink-0"
            />
            <h3 data-test-id={`item-name-${item.id}`} className="theme-heading min-w-0 truncate text-sm font-bold">
              {item.name}
            </h3>
          </div>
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
              {(!item.isPresent || annualUpkeep > 0) && (
                <span data-test-id={`item-monthly-cost-${item.id}`} className="text-slate-600 dark:text-slate-300">
                  ${realMonthlyCost.toFixed(2)}/mo
                </span>
              )}
              <span data-test-id={`item-cost-per-use-${item.id}`} className="text-slate-600 dark:text-slate-300">
                ${costPerUse.toFixed(2)}/use
              </span>
            </div>
          </>
        </CardContent>
      )}
    </Card>
  )
}

export default HomeItemCard
