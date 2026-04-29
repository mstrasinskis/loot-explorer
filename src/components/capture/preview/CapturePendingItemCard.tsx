import type React from 'react'
import { getAnnualUsageFrequencyLabel } from '../../../annualUsageFrequency'
import { calculateCostPerUse, normalizeAnnualUpkeep } from '../../../utils/itemCostUtils'
import AnnualUsageFrequencyField from '../../item/AnnualUsageFrequencyField'
import ColorSwatch from '../../item/ColorSwatch'
import ItemTagChip from '../../item/ItemTagChip'
import PresentBadge from '../../item/PresentBadge'
import PresentIcon from '../../item/PresentIcon'
import PresentToggle from '../../item/PresentToggle'
import PurchaseDateField from '../../item/PurchaseDateField'
import { PRESENT_LABEL } from '../../../itemPresent'
import { getItemSizeDisplayName } from '../../../itemSize'
import { parseDateInputValue, toDateInputValue } from '../../../utils/dateInputUtils'
import { getItemIndexBadgeStyle, ITEM_BADGE_CORNER_TRANSLATE } from './capturePreviewUtils'
import type { PendingItem, SimilarExistingItem } from './types'
import { MoneyNumberField } from '../../fields/MoneyNumberField'
import { Badge } from '../../ui/badge'
import { Button } from '../../ui/button'
import { Card } from '../../ui/card'

type CapturePendingItemCardProps = {
  item: PendingItem
  index: number
  similarItems: SimilarExistingItem[]
  onOpenEditor: (item: PendingItem) => void
  onToggleIgnore: (id: string) => void
  onUpdateItem: (id: string, updates: Partial<PendingItem>) => void
}

const CapturePendingItemCard: React.FC<CapturePendingItemCardProps> = ({
  item,
  index,
  similarItems,
  onOpenEditor,
  onToggleIgnore,
  onUpdateItem,
}) => {
  const costPerUse = calculateCostPerUse(
    item.purchasePrice || 0,
    item.purchaseDate,
    normalizeAnnualUpkeep(item.annualUpkeep),
    item.annualUsageFrequency,
    undefined,
    item.usageHistory,
  )

  return (
    <Card
      onClick={() => onOpenEditor(item)}
      className={`theme-surface relative flex gap-4 rounded-3xl p-4 shadow-sm transition-all duration-300 ${
        item.ignored ? 'opacity-40 grayscale dark:border-slate-800' : 'opacity-100 dark:border-slate-800'
      } cursor-pointer`}
    >
      {item.isPresent && (
        <PresentBadge
          testId={`capture-item-present-badge-${index + 1}`}
          className="left-10 top-3 h-8 w-8"
        />
      )}
      <div className="absolute left-0 top-0 z-10">
        <div
          data-test-id={`capture-item-index-${index + 1}`}
          className="flex h-8 w-8 items-center justify-center rounded-full border-2 text-xs font-black shadow-sm"
          style={{
            ...getItemIndexBadgeStyle(item.color),
            transform: ITEM_BADGE_CORNER_TRANSLATE,
          }}
        >
          {index + 1}
        </div>
      </div>
      <div className="theme-surface h-24 w-24 flex-shrink-0 overflow-hidden rounded-full bg-slate-50 dark:bg-slate-800">
        <img src={item.croppedPhoto} alt={item.name} className="w-full h-full object-cover" />
      </div>
      <div className="flex-1 min-w-0 py-1 space-y-2">
        <div className="flex items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-2">
            <ColorSwatch color={item.color} className="h-3.5 w-3.5 shrink-0" />
            <h3 className={`theme-heading min-w-0 truncate font-bold ${item.ignored ? 'line-through' : ''}`}>{item.name}</h3>
          </div>
          <Button
            type="button"
            variant="ghost"
            onClick={(event) => {
              event.stopPropagation()
              onToggleIgnore(item.id)
            }}
            className={`shrink-0 rounded-2xl px-4 py-2 transition-all active:scale-90 font-bold text-xs ${
              item.ignored ? 'bg-blue-600 text-white shadow-lg shadow-blue-100 dark:shadow-none' : 'bg-slate-50 text-slate-400 hover:bg-red-50 hover:text-red-500 dark:bg-slate-800 dark:text-slate-500 dark:hover:bg-red-950/60 dark:hover:text-red-300'
            }`}
          >
            {item.ignored ? 'KEEP' : 'IGNORE'}
          </Button>
        </div>
        {item.description && (
          <p className={`line-clamp-2 text-[11px] leading-snug text-slate-600 dark:text-slate-300 ${item.ignored ? 'line-through' : ''}`}>
            {item.description}
          </p>
        )}
        {!item.ignored && (
          <div className="space-y-3" onClick={(event) => event.stopPropagation()}>
            <label className="block space-y-1">
              <div className="flex items-center justify-between gap-2">
                <span className="theme-subtle-text block text-[10px] font-bold uppercase tracking-wide">Price</span>
                <PresentToggle
                  value={item.isPresent}
                  onChange={(isPresent) => {
                    onUpdateItem(item.id, {
                      isPresent,
                      purchasePrice: isPresent ? 0 : item.purchasePrice,
                    })
                  }}
                  testId={`capture-item-present-toggle-${index + 1}`}
                />
              </div>
              {item.isPresent ? (
                <div
                  data-test-id={`capture-item-present-label-${index + 1}`}
                  className="flex w-full items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-sm font-semibold text-amber-900 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100"
                >
                  <PresentIcon className="h-4 w-4 text-amber-500 dark:text-amber-300" />
                  <span>{PRESENT_LABEL}</span>
                </div>
              ) : (
                <MoneyNumberField
                  step={0.01}
                  testId={`capture-item-price-input-${index + 1}`}
                  value={Number.isFinite(item.purchasePrice) ? item.purchasePrice : null}
                  onChange={(purchasePrice) => {
                    onUpdateItem(item.id, {
                      purchasePrice: purchasePrice ?? 0,
                    })
                  }}
                  controlClassName="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-700 outline-none transition focus:border-blue-400 focus:bg-white dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:focus:bg-slate-900"
                />
              )}
            </label>
            <AnnualUsageFrequencyField
              value={item.annualUsageFrequency}
              onChange={(annualUsageFrequency) => {
                onUpdateItem(item.id, { annualUsageFrequency })
              }}
              testIdPrefix={`capture-item-annual-usage-frequency-${index + 1}`}
              control="select"
              variant="inline"
            />
            <PurchaseDateField
              purchaseDateInput={item.purchaseDateInput}
              purchaseDate={toDateInputValue(item.purchaseDate)}
              onChange={(updates) => {
                const nextPurchaseDate = parseDateInputValue(updates.purchaseDate)
                if (Number.isNaN(nextPurchaseDate)) {
                  return
                }

                onUpdateItem(item.id, {
                  purchaseDate: nextPurchaseDate,
                  purchaseDateInput: updates.purchaseDateInput,
                })
              }}
              testIdPrefix={`capture-item-${index + 1}-purchase-date`}
              variant="inline"
            />
            <p
              data-test-id={`capture-item-cost-per-use-${index + 1}`}
              className="text-[11px] font-semibold text-slate-600 dark:text-slate-300"
            >
              Cost per use: ${costPerUse.toFixed(2)}/use
            </p>
          </div>
        )}
        <div className="mb-2 flex flex-wrap gap-1">
          {item.tags.map((tag) => (
            <ItemTagChip key={tag} tag={tag} />
          ))}
        </div>
        {!item.ignored && (
          <div className="theme-subtle-text flex flex-wrap gap-2 text-[10px] font-bold uppercase">
            <Badge variant="secondary" className="rounded-md bg-slate-50 px-2 py-1 text-[10px] font-bold uppercase dark:bg-slate-800">size {getItemSizeDisplayName(item.size)}</Badge>
            <Badge variant="secondary" className="rounded-md bg-slate-50 px-2 py-1 text-[10px] font-bold uppercase dark:bg-slate-800">{item.material}</Badge>
            <Badge variant="secondary" className="rounded-md bg-slate-50 px-2 py-1 text-[10px] font-bold uppercase dark:bg-slate-800">{item.weight ? `${item.weight} kg` : 'N/A'}</Badge>
            <Badge variant="secondary" className="rounded-md bg-slate-50 px-2 py-1 text-[10px] font-bold uppercase dark:bg-slate-800">{getAnnualUsageFrequencyLabel(item.annualUsageFrequency)}</Badge>
          </div>
        )}
        {!item.ignored && similarItems.length > 0 && (
          <div
            data-test-id={`capture-item-similar-list-${index + 1}`}
            className="space-y-2 rounded-2xl border border-amber-200/80 bg-amber-50/70 p-3 dark:border-amber-900/60 dark:bg-amber-950/30"
            onClick={(event) => event.stopPropagation()}
          >
            <p className="text-[10px] font-black uppercase tracking-[0.18em] text-amber-900 dark:text-amber-100">
              Possible duplicates
            </p>
            <div className="space-y-2">
              {similarItems.map((similarItem, similarIndex) => (
                <div
                  key={similarItem.item.id}
                  data-test-id={`capture-item-similar-row-${index + 1}-${similarIndex + 1}`}
                  className="flex items-center gap-3 rounded-2xl bg-white/80 px-3 py-2 dark:bg-slate-900/60"
                >
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-xl bg-slate-100 dark:bg-slate-800">
                    {similarItem.photo ? (
                      <img
                        src={similarItem.photo}
                        alt={similarItem.item.name}
                        className="h-full w-full object-cover"
                      />
                    ) : (
                      <ColorSwatch color={similarItem.item.color} className="h-5 w-5" />
                    )}
                  </div>
                  <div className="min-w-0">
                    <p
                      data-test-id={`capture-item-similar-name-${index + 1}-${similarIndex + 1}`}
                      className="truncate text-sm font-bold text-slate-900 dark:text-slate-100"
                    >
                      {similarItem.item.name}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </Card>
  )
}

export default CapturePendingItemCard
