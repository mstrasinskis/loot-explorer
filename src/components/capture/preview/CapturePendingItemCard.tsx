import React from 'react'
import { PencilIcon } from '@heroicons/react/24/outline'
import type { Item } from '../../../db'
import ItemColorChip from '../../item/ItemColorChip'
import ItemMaterialChip from '../../item/ItemMaterialChip'
import ItemSizeChip from '../../item/ItemSizeChip'
import ItemTagChip from '../../item/ItemTagChip'
import ItemWeightChip from '../../item/ItemWeightChip'
import PresentBadge from '../../item/PresentBadge'
import ColorSwatch from '../../item/ColorSwatch'
import BasicSectionDialog from '../../item/sections/BasicSectionDialog'
import PhysicalSectionDialog from '../../item/sections/PhysicalSectionDialog'
import PhotoEditDialog from '../../item/PhotoEditDialog'
import CostUsageSectionFormFields, { buildCostUsageDraft, costUsageDraftToUpdates } from '../../item/sections/CostUsageSectionFormFields'
import { getItemIndexBadgeStyle } from './capturePreviewUtils'
import type { PendingItem, SimilarExistingItem } from './types'
import { Button } from '../../ui/button'
import { Card, CardContent, CardFooter } from '../../ui/card'

type SectionId = 'basic' | 'physical'

const pendingToItem = (pending: PendingItem): Item => ({
  id: pending.id,
  creationTime: 0,
  lastEditedTime: 0,
  name: pending.name,
  owner: pending.owner,
  description: pending.description,
  size: pending.size,
  tags: pending.tags,
  color: pending.color,
  material: pending.material,
  purchaseDate: pending.purchaseDate,
  purchaseDateInput: pending.purchaseDateInput,
  purchasePrice: pending.purchasePrice || 0,
  annualUpkeep: pending.annualUpkeep,
  annualUsageFrequency: pending.annualUsageFrequency,
  storedIn: pending.storedIn,
  isContainer: pending.isContainer,
  isPresent: pending.isPresent,
  weight: pending.weight,
  detected: pending.detected,
})

const ContentSection: React.FC<{
  title: string
  onEdit?: () => void
  children: React.ReactNode
}> = ({ title, onEdit, children }) => (
  <div>
    <div className="mb-1.5 flex items-center justify-between">
      <h4 className="theme-subtle-text text-[9px] font-black uppercase tracking-widest">{title}</h4>
      {onEdit && (
        <Button type="button" variant="ghost" size="sm" onClick={onEdit} className="h-6 gap-1 px-2 text-xs">
          <PencilIcon className="h-3 w-3" aria-hidden="true" />
          <span>Edit</span>
        </Button>
      )}
    </div>
    {children}
  </div>
)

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
  onToggleIgnore,
  onUpdateItem,
}) => {
  const [openSection, setOpenSection] = React.useState<SectionId | null>(null)
  const [isPhotoModalOpen, setIsPhotoModalOpen] = React.useState(false)
  const [costDraft, setCostDraft] = React.useState(() => buildCostUsageDraft(pendingToItem(item)))

  const handleCostChange = (draft: ReturnType<typeof buildCostUsageDraft>) => {
    setCostDraft(draft)
    onUpdateItem(item.id, costUsageDraftToUpdates(draft))
  }

  return (
    <>
      <Card id={`capture-card-${item.id}`} className={`relative py-0 gap-0 transition-all duration-300 ${item.ignored ? 'opacity-40 grayscale' : ''}`}>
        {/* Index badge */}
        <div className="absolute left-3 top-3 z-10">
          <div
            data-test-id={`capture-item-index-${index + 1}`}
            className="flex h-7 w-7 items-center justify-center rounded-full border-2 text-xs font-black shadow-sm"
            style={getItemIndexBadgeStyle(item.color)}
          >
            {index + 1}
          </div>
        </div>

        <CardContent className="p-6">
          <div className="flex flex-col items-center gap-4 md:gap-6 sm:flex-row sm:items-start">
            {/* Photo */}
            <div className="relative shrink-0">
              <button
                type="button"
                onClick={() => setIsPhotoModalOpen(true)}
                aria-label={`Edit photo for ${item.name}`}
                className="group relative block size-[100px] md:size-[120px] md:mt-3 overflow-hidden rounded-full shadow-2xl focus:outline-none"
              >
                <img src={item.croppedPhoto} alt={item.name} className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.02]" />
              </button>
              {item.isPresent && (
                <PresentBadge testId={`capture-item-present-badge-${index + 1}`} className="left-1 top-1" />
              )}
            </div>

            {/* Sections */}
            <div className="min-w-0 flex-1 flex flex-col gap-8">
              {/* Basic */}
              <ContentSection
                title="Basic"
                onEdit={!item.ignored ? () => setOpenSection('basic') : undefined}
              >
                <div className="flex flex-col gap-1.5">
                  <h3 className={`theme-heading font-black text-xl leading-tight tracking-tight ${item.ignored ? 'line-through' : ''}`}>
                    {item.name}
                  </h3>
                  {item.description && (
                    <p className={`line-clamp-2 text-xs leading-snug text-slate-600 dark:text-slate-300 ${item.ignored ? 'line-through' : ''}`}>
                      {item.description}
                    </p>
                  )}
                  {item.tags.length > 0 && (
                    <div className="flex flex-wrap gap-1">
                      {item.tags.map((tag) => (
                        <ItemTagChip key={tag} tag={tag} />
                      ))}
                    </div>
                  )}
                </div>
              </ContentSection>

              {!item.ignored && (
                <>
                  {/* Cost & Usage — inline form */}
                  <ContentSection title="Cost & Usage">
                    <div className="rounded-2xl border border-border bg-muted/40 shadow p-3">
                      <CostUsageSectionFormFields
                        draft={costDraft}
                        onChange={handleCostChange}
                        className="space-y-3"
                      />
                    </div>
                  </ContentSection>

                  {/* Physical */}
                  <ContentSection title="Physical" onEdit={() => setOpenSection('physical')}>
                    <div className="flex flex-wrap gap-2">
                      <ItemSizeChip itemSize={item.size} />
                      <ItemWeightChip weight={item.weight} />
                      <ItemMaterialChip material={item.material} />
                      <ItemColorChip color={item.color} />
                    </div>
                  </ContentSection>
                </>
              )}
            </div>
          </div>

          {/* Similar items */}
          {!item.ignored && similarItems.length > 0 && (
            <div
              data-test-id={`capture-item-similar-list-${index + 1}`}
              className="mt-4 space-y-2 rounded-2xl border border-amber-200/80 bg-amber-50/70 p-3 dark:border-amber-900/60 dark:bg-amber-950/30"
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
                        <img src={similarItem.photo} alt={similarItem.item.name} className="h-full w-full object-cover" />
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
        </CardContent>

        <CardFooter className="border-t border-border px-4 py-4 justify-center">
          <Button
            type="button"
            variant={item.ignored ? 'default' : 'outline'}
            data-test-id={`capture-item-ignore-toggle-${index + 1}`}
            onClick={() => onToggleIgnore(item.id)}
          >
            {item.ignored ? 'Keep' : 'Ignore'}
          </Button>
        </CardFooter>
      </Card>

      <PhotoEditDialog
        open={isPhotoModalOpen}
        onClose={() => setIsPhotoModalOpen(false)}
        photo={item.croppedPhoto}
        itemName={item.name}
        onSave={async (photo) => { onUpdateItem(item.id, { croppedPhoto: photo }) }}
      />
      <BasicSectionDialog
        open={openSection === 'basic'}
        onClose={() => setOpenSection(null)}
        item={pendingToItem(item)}
        photo={item.croppedPhoto}
        onSave={async (updatedItem) => {
          onUpdateItem(item.id, {
            name: updatedItem.name,
            description: updatedItem.description,
            tags: updatedItem.tags,
          })
        }}
      />
      <PhysicalSectionDialog
        open={openSection === 'physical'}
        onClose={() => setOpenSection(null)}
        item={pendingToItem(item)}
        photo={item.croppedPhoto}
        onSave={async (updatedItem) => {
          onUpdateItem(item.id, {
            size: updatedItem.size,
            weight: updatedItem.weight,
            color: updatedItem.color,
            material: updatedItem.material,
          })
        }}
      />
    </>
  )
}

export default CapturePendingItemCard
