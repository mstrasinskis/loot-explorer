import React from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useLiveQuery } from 'dexie-react-hooks'
import { PauseCircleIcon, XMarkIcon } from '@heroicons/react/24/solid'
import { ArrowUturnLeftIcon, ArrowUturnRightIcon, ChevronLeftIcon, ChevronRightIcon, PencilIcon, PhotoIcon } from '@heroicons/react/24/outline'
import { getAnnualUsageFrequencyLabel } from '../../annualUsageFrequency'
import { calculateCostPerUse, calculateMonthlyOwnershipCost, normalizeAnnualUpkeep } from '../../utils/itemCostUtils'
import { formatItemAge } from '../../utils/itemAgeUtils'
import ColorSwatch from './ColorSwatch'
import ItemMaterialChip from './ItemMaterialChip'
import ItemSizeChip from './ItemSizeChip'
import ItemTagChip from './ItemTagChip'
import ItemWeightChip from './ItemWeightChip'
import PresentBadge from './PresentBadge'
import ContainerBadge from './ContainerBadge'
import { deleteItemWithPhoto, getAllItems, getItemById, getItemPhoto, saveItemWithPhoto, updateItemUsageHistory } from '../../itemStore'
import { useHomeFiltersStore } from '../../store'
import { filterHomeItems, filterHomeItemsBySearch, parseSearchQuery } from '../home/itemList/homeItemListUtils'
import { formatItemPurchasePrice } from '../../itemPresent'
import { isItemOwnerMe } from '../../itemOwner'
import { appendUsageHistoryEntry, isUsagePaused, type UsageHistoryEventType } from '../../usageHistory'
import { useAppDialog } from '../../hooks/useAppDialog'
import { useCamera } from '../../hooks/useCamera'
import { MAX_IMAGE_SIZE } from '../../constants'
import { resizeImage, rotateImage } from '../../utils/imageUtils'
import { Button } from '../ui/button'
import { Dialog, DialogContent, DialogTitle } from '../ui/dialog'
import BasicSectionDialog from './sections/BasicSectionDialog'
import CostUsageSectionDialog from './sections/CostUsageSectionDialog'
import PhysicalSectionDialog from './sections/PhysicalSectionDialog'

type SectionId = 'basic' | 'cost' | 'physical'

const Section: React.FC<{ alt?: boolean; children: React.ReactNode; testId?: string }> = ({ alt, children, testId }) => (
  <section data-test-id={testId} className={alt ? 'bg-muted/40' : ''}>
    <div className="mx-auto grid max-w-6xl grid-cols-12 gap-4 px-4 py-8 md:px-8 md:py-12">
      {children}
    </div>
  </section>
)

const SectionHeader: React.FC<{ title: string; onEdit?: () => void; editTestId?: string }> = ({ title, onEdit, editTestId }) => (
  <div className="col-span-12 mb-2 flex items-center justify-between">
    <h2 className="theme-subtle-text text-xs font-black uppercase tracking-widest">{title}</h2>
    {onEdit && (
      <Button type="button" variant="ghost" size="sm" onClick={onEdit} data-test-id={editTestId}>
        <PencilIcon className="h-4 w-4" aria-hidden="true" />
        <span>Edit</span>
      </Button>
    )}
  </div>
)

const Field: React.FC<{ label: string; value: string; testId: string; capitalize?: boolean }> = ({ label, value, testId, capitalize = true }) => (
  <div className="space-y-1">
    <span className="theme-subtle-text text-[10px] font-black uppercase tracking-widest">{label}</span>
    <p data-test-id={testId} className={`theme-heading font-bold md:text-2xl ${capitalize ? 'capitalize' : ''}`}>{value || 'N/A'}</p>
  </div>
)

const ItemDetail: React.FC = () => {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const item = useLiveQuery(async () => getItemById(id || ''), [id])
  const itemPhoto = useLiveQuery(async () => (await getItemPhoto(id || ''))?.photo ?? null, [id])
  const allItems = useLiveQuery(() => getAllItems(), [])
  const { searchQuery, deselectedTags, deselectedMaterials, deselectedColors, deselectedSizes } = useHomeFiltersStore()
  const { capturePhoto } = useCamera()

  const visibleItems = React.useMemo(() => {
    if (!allItems) return []
    const filtered = filterHomeItems(allItems, deselectedTags, deselectedMaterials, deselectedColors, deselectedSizes)
    return filterHomeItemsBySearch(filtered, parseSearchQuery(searchQuery))
  }, [allItems, deselectedTags, deselectedMaterials, deselectedColors, deselectedSizes, searchQuery])

  const currentIndex = React.useMemo(() => visibleItems.findIndex((i) => i.id === id), [visibleItems, id])
  const canNavigateBetweenItems = currentIndex !== -1 && visibleItems.length > 1

  const goToPrevItem = React.useCallback(() => {
    if (!canNavigateBetweenItems) return
    const prev = (currentIndex - 1 + visibleItems.length) % visibleItems.length
    navigate(`/item/${visibleItems[prev].id}`)
  }, [canNavigateBetweenItems, currentIndex, visibleItems, navigate])

  const goToNextItem = React.useCallback(() => {
    if (!canNavigateBetweenItems) return
    const next = (currentIndex + 1) % visibleItems.length
    navigate(`/item/${visibleItems[next].id}`)
  }, [canNavigateBetweenItems, currentIndex, visibleItems, navigate])
  const { dialogNode, showAlert, showConfirm } = useAppDialog()

  const [openSection, setOpenSection] = React.useState<SectionId | null>(null)
  const [isPhotoModalOpen, setIsPhotoModalOpen] = React.useState(false)
  const [photoDraft, setPhotoDraft] = React.useState('')
  const [isProcessingPhoto, setIsProcessingPhoto] = React.useState(false)
  const [isSavingPhoto, setIsSavingPhoto] = React.useState(false)

  const currentPhoto = itemPhoto ?? ''
  const hasDraftPhoto = photoDraft.trim() !== ''
  const hasPhotoChanges = photoDraft.trim() !== currentPhoto.trim()
  const canDismissPhotoModal = !isProcessingPhoto && !isSavingPhoto

  React.useEffect(() => {
    if (!item) return
    const previousTitle = document.title
    document.title = item.name
    return () => { document.title = previousTitle }
  }, [item])

  const openPhotoModal = React.useCallback(() => {
    setPhotoDraft(currentPhoto)
    setIsPhotoModalOpen(true)
  }, [currentPhoto])

  const closePhotoModal = React.useCallback(() => {
    if (!canDismissPhotoModal) return
    setPhotoDraft(currentPhoto)
    setIsPhotoModalOpen(false)
  }, [canDismissPhotoModal, currentPhoto])

  const handleCapturePhoto = async () => {
    try {
      setIsProcessingPhoto(true)
      const file = await capturePhoto()
      if (file) {
        const base64 = await resizeImage(file, MAX_IMAGE_SIZE)
        setPhotoDraft(base64)
      }
    } catch (error) {
      console.error('Photo error:', error)
      void showAlert({
        title: 'Photo capture failed',
        message: 'The camera could not provide a photo. Please try again.',
        variant: 'danger',
      })
    } finally {
      setIsProcessingPhoto(false)
    }
  }

  const handleRotatePhoto = async (quarterTurns: number) => {
    if (!hasDraftPhoto) return
    try {
      setIsProcessingPhoto(true)
      const rotatedPhoto = await rotateImage(photoDraft, quarterTurns)
      setPhotoDraft(rotatedPhoto)
    } catch (error) {
      console.error('Photo rotation error:', error)
      void showAlert({
        title: 'Photo rotation failed',
        message: 'The photo could not be rotated. Please try again.',
        variant: 'danger',
      })
    } finally {
      setIsProcessingPhoto(false)
    }
  }

  const handleSavePhoto = async () => {
    if (!item || !hasPhotoChanges) return
    try {
      setIsSavingPhoto(true)
      await saveItemWithPhoto(item, photoDraft)
      setIsPhotoModalOpen(false)
    } catch (error) {
      console.error('Photo save error:', error)
      void showAlert({
        title: 'Photo update failed',
        message: 'The photo could not be updated. Please try again.',
        variant: 'danger',
      })
    } finally {
      setIsSavingPhoto(false)
    }
  }

  const handleDelete = async () => {
    const shouldDelete = await showConfirm({
      title: 'Delete item?',
      message: 'This removes the item and its photo from your collection.',
      variant: 'danger',
      confirmLabel: 'Delete',
    })
    if (!shouldDelete) return
    await deleteItemWithPhoto(id || '')
    navigate('/')
  }

  const appendUsageEvent = async (eventType: UsageHistoryEventType) => {
    if (!item) return
    await updateItemUsageHistory(item.id, appendUsageHistoryEntry(item.usageHistory, eventType))
  }

  if (item === undefined || itemPhoto === undefined) {
    return <div className="theme-muted-text p-8 text-center font-bold animate-pulse">Loading...</div>
  }
  if (item === null) {
    return <div className="p-8 text-center text-red-500 font-bold">Item not found</div>
  }

  const annualUpkeep = normalizeAnnualUpkeep(item.annualUpkeep)
  const isPaused = isUsagePaused(item.usageHistory)
  const monthlyOwnershipCost = calculateMonthlyOwnershipCost(item.purchasePrice || 0, item.purchaseDate, annualUpkeep)
  const costPerUse = calculateCostPerUse(
    item.purchasePrice || 0,
    item.purchaseDate,
    annualUpkeep,
    item.annualUsageFrequency,
    undefined,
    item.usageHistory,
  )

  return (
    <div data-test-id="item-detail-page">
      {canNavigateBetweenItems && (
        <>
          <button
            type="button"
            onClick={goToPrevItem}
            data-test-id="item-detail-prev-button"
            aria-label="Previous item"
            className="fixed left-3 top-1/2 z-30 flex h-12 w-12 -translate-y-1/2 items-center justify-center rounded-full border border-border bg-card text-foreground shadow-lg transition-colors hover:bg-accent md:left-6"
          >
            <ChevronLeftIcon className="h-5 w-5" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={goToNextItem}
            data-test-id="item-detail-next-button"
            aria-label="Next item"
            className="fixed right-3 top-1/2 z-30 flex h-12 w-12 -translate-y-1/2 items-center justify-center rounded-full border border-border bg-card text-foreground shadow-lg transition-colors hover:bg-accent md:right-6"
          >
            <ChevronRightIcon className="h-5 w-5" aria-hidden="true" />
          </button>
        </>
      )}

      {/* Basic */}
      <Section testId="item-detail-section-basic">
        <SectionHeader title="Basic" onEdit={() => setOpenSection('basic')} editTestId="item-detail-edit-basic-button" />

        <div className="col-span-12 flex justify-center md:col-span-4 md:justify-start">
          <div className="relative aspect-square w-full max-w-[220px]">
            <Button
              type="button"
              data-test-id="item-detail-photo-button"
              aria-label={itemPhoto ? `Open photo for ${item.name}` : `Add photo for ${item.name}`}
              onClick={openPhotoModal}
              variant="ghost"
              className="group relative h-full w-full overflow-hidden rounded-full p-0 shadow-2xl"
            >
              {itemPhoto ? (
                <img data-test-id="item-detail-photo" src={itemPhoto} alt={item.name} className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.02]" />
              ) : (
                <div className="flex h-full w-full flex-col items-center justify-center gap-3 bg-muted text-muted-foreground transition-colors group-hover:bg-muted/70">
                  <PhotoIcon className="h-12 w-12" aria-hidden="true" />
                  <span className="text-xs font-black uppercase tracking-[0.24em]">Add photo</span>
                </div>
              )}
            </Button>
            {isPaused && (
              <div data-test-id="item-detail-paused-overlay" className="pointer-events-none absolute inset-0 flex items-center justify-center rounded-full bg-slate-950/55 text-white">
                <PauseCircleIcon className="h-20 w-20 drop-shadow-xl" aria-hidden="true" />
              </div>
            )}
            {item.isPresent && (
              <PresentBadge testId="item-detail-present-badge" className="left-2 top-2" />
            )}
            {item.isContainer && (
              <ContainerBadge
                testId="item-detail-container-badge"
                className={item.isPresent ? 'left-12 top-2' : 'left-2 top-2'}
              />
            )}
          </div>
        </div>

        <div className="col-span-12 flex flex-col gap-4 md:col-span-8">
          <div className="flex items-center gap-3">
            <h1 data-test-id="item-detail-name" className="theme-heading min-w-0 text-3xl font-black leading-tight tracking-tight md:text-4xl">
              {item.name}
            </h1>
          </div>
          {item.description && (
            <p data-test-id="item-detail-description" className="font-medium leading-relaxed text-slate-600 dark:text-slate-300">
              {item.description}
            </p>
          )}
          {item.tags.length > 0 && (
            <div data-test-id="item-detail-tags" className="flex flex-wrap gap-2">
              {item.tags.map((tag) => (
                <ItemTagChip key={tag} tag={tag} size="xl" />
              ))}
            </div>
          )}
          <Field label="Age" value={formatItemAge(item.purchaseDate)} testId="item-detail-purchase-date" />
          {!isItemOwnerMe(item.owner) && (
            <Field label="Owner" value={item.owner} testId="item-detail-owner" />
          )}
        </div>
      </Section>

      {/* Cost & Usage */}
      {/* Cost & Usage + Physical */}
      <section className="bg-muted/40">
        <div className="mx-auto grid max-w-6xl grid-cols-1 gap-8 px-4 py-8 md:grid-cols-2 md:gap-12 md:px-8 md:py-12">
          <div data-test-id="item-detail-section-cost">
            <SectionHeader title="Cost & Usage" onEdit={() => setOpenSection('cost')} editTestId="item-detail-edit-cost-button" />
            <div className="space-y-5">
              <Field label="Estimated Price (USD)" value={formatItemPurchasePrice(item.purchasePrice || 0, item.isPresent === true)} testId="item-detail-price" capitalize={false} />
              {annualUpkeep > 0 && (
                <Field label="Annual Upkeep" value={`$${annualUpkeep.toFixed(2)}/yr`} testId="item-detail-annual-upkeep" capitalize={false} />
              )}
              <Field label="Usage Frequency" value={getAnnualUsageFrequencyLabel(item.annualUsageFrequency)} testId="item-detail-annual-usage-frequency" />
              {item.isPresent && (
                <Field label="Status" value="Present" testId="item-detail-present-status" />
              )}
            </div>
          </div>

          <div data-test-id="item-detail-section-physical">
            <SectionHeader title="Physical" onEdit={() => setOpenSection('physical')} editTestId="item-detail-edit-physical-button" />
            <div className="space-y-5">
              <div className="flex flex-col gap-y-2">
                <span className="theme-subtle-text text-[10px] font-black uppercase tracking-widest">Size</span>
                <ItemSizeChip itemSize={item.size} size="xl" testId="item-detail-size" />
              </div>
              <div className="flex flex-col gap-y-2">
                <span className="theme-subtle-text text-[10px] font-black uppercase tracking-widest">Material</span>
                <ItemMaterialChip material={item.material} size="xl" testId="item-detail-material" />
              </div>
              <div className="flex flex-col gap-y-2">
                <span className="theme-subtle-text text-[10px] font-black uppercase tracking-widest">Weight</span>
                <ItemWeightChip weight={item.weight} size="xl" testId="item-detail-weight" />
              </div>
              <div className="flex flex-col gap-y-2">
                <span className="theme-subtle-text text-[10px] font-black uppercase tracking-widest">Color</span>
                <div className="flex items-center gap-2">
                  <ColorSwatch color={item.color} className="h-5 w-5 shrink-0" />
                  <span data-test-id="item-detail-color-name" className="theme-heading font-bold capitalize">{item.color || 'N/A'}</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Insights */}
      <Section alt testId="item-detail-section-insights">
        <SectionHeader title="Insights" />

        <div className="col-span-12 md:col-start-5 md:col-span-8 grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <Field label="Cost Per Use" value={`$${costPerUse.toFixed(2)}/use`} testId="item-detail-cost-per-use" capitalize={false} />
          </div>
          {(!item.isPresent || annualUpkeep > 0) && (
            <div>
              <Field label="Monthly Ownership Cost" value={`$${monthlyOwnershipCost.toFixed(2)}/mo`} testId="item-detail-monthly-cost" capitalize={false} />
            </div>
          )}
        </div>
      </Section>

      {/* Bottom actions */}
      <Section testId="item-detail-section-actions">
        <div className="col-span-12 flex flex-wrap items-center justify-center gap-3">
          {isPaused && (
            <Button
              type="button"
              data-test-id="item-detail-just-used-button"
              onClick={() => { void appendUsageEvent('single-use') }}
            >
              Just Used
            </Button>
          )}
          <Button
            type="button"
            variant="secondary"
            data-test-id="item-detail-toggle-usage-button"
            onClick={() => { void appendUsageEvent(isPaused ? 'resume' : 'pause') }}
          >
            {isPaused ? 'Resume Usage' : 'Pause Usage'}
          </Button>
          <Button
            type="button"
            onClick={handleDelete}
            data-test-id="delete-item-button"
            variant="destructive"
          >
            Delete
          </Button>
        </div>
        <div className="col-span-12 mt-4 text-center text-[10px] font-black uppercase tracking-[0.18em] text-muted-foreground">
          Added <span data-test-id="item-detail-created" className="ml-1 normal-case tracking-normal">{new Date(item.creationTime).toLocaleDateString()}</span>
        </div>
      </Section>

      {/* Section edit dialogs */}
      <BasicSectionDialog
        open={openSection === 'basic'}
        onClose={() => setOpenSection(null)}
        item={item}
        photo={currentPhoto}
      />
      <CostUsageSectionDialog
        open={openSection === 'cost'}
        onClose={() => setOpenSection(null)}
        item={item}
        photo={currentPhoto}
      />
      <PhysicalSectionDialog
        open={openSection === 'physical'}
        onClose={() => setOpenSection(null)}
        item={item}
        photo={currentPhoto}
      />

      {/* Photo dialog */}
      <Dialog
        open={isPhotoModalOpen}
        onOpenChange={(open) => { if (!open) closePhotoModal() }}
      >
        <DialogContent aria-describedby={undefined} data-test-id="item-detail-photo-modal">
          <DialogTitle>
            <span className="sr-only">{item.name} photo</span>
          </DialogTitle>
          <div className="relative flex max-h-full w-full flex-col gap-4">
            <div>
              <Button
                type="button"
                data-test-id="item-detail-photo-modal-close"
                aria-label="Close photo modal"
                onClick={closePhotoModal}
                disabled={!canDismissPhotoModal}
                variant="secondary"
                size="icon"
              >
                <XMarkIcon className="h-6 w-6" aria-hidden="true" />
              </Button>
            </div>
            <div className="relative flex min-h-[320px] items-center justify-center p-4 md:min-h-[420px] md:p-8">
              {hasDraftPhoto ? (
                <img
                  data-test-id="item-detail-photo-modal-image"
                  src={photoDraft}
                  alt={item.name}
                  className="max-h-[70vh] w-full object-contain"
                />
              ) : (
                <div
                  data-test-id="item-detail-photo-modal-empty"
                  className="flex flex-col items-center justify-center gap-4 text-center text-slate-300"
                >
                  <PhotoIcon className="h-20 w-20" aria-hidden="true" />
                  <div className="space-y-2">
                    <p className="text-lg font-black uppercase tracking-[0.24em]">No photo yet</p>
                    <p className="text-sm font-medium text-slate-400">Capture one below.</p>
                  </div>
                </div>
              )}
              {(isProcessingPhoto || isSavingPhoto) && (
                <div className="absolute inset-0 flex items-center justify-center bg-slate-950/45 backdrop-blur-sm">
                  <div className="h-10 w-10 animate-spin rounded-full border-2 border-white border-t-transparent"></div>
                </div>
              )}
            </div>

            <div className="flex flex-col gap-4 border-t border-white/10 bg-white/10 p-4 backdrop-blur-sm md:flex-row md:items-center md:justify-between">
              <div className="flex flex-wrap gap-3">
                <Button
                  type="button"
                  data-test-id="item-detail-photo-modal-capture-button"
                  onClick={() => { void handleCapturePhoto() }}
                  disabled={isProcessingPhoto || isSavingPhoto}
                >
                  {hasDraftPhoto ? 'Replace Photo' : 'Add Photo'}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  data-test-id="item-detail-photo-modal-rotate-left-button"
                  onClick={() => { void handleRotatePhoto(-1) }}
                  disabled={!hasDraftPhoto || isProcessingPhoto || isSavingPhoto}
                >
                  <ArrowUturnLeftIcon className="h-5 w-5" aria-hidden="true" />
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  data-test-id="item-detail-photo-modal-rotate-right-button"
                  onClick={() => { void handleRotatePhoto(1) }}
                  disabled={!hasDraftPhoto || isProcessingPhoto || isSavingPhoto}
                >
                  <ArrowUturnRightIcon className="h-5 w-5" aria-hidden="true" />
                </Button>
              </div>
              <Button
                type="button"
                data-test-id="item-detail-photo-modal-save-button"
                onClick={() => { void handleSavePhoto() }}
                disabled={!hasPhotoChanges || isProcessingPhoto || isSavingPhoto}
              >
                Save Photo
              </Button>
            </div>

          </div>
        </DialogContent>
      </Dialog>

      {dialogNode}
    </div>
  )
}

export default ItemDetail
