import React from 'react'
import { AdjustmentsHorizontalIcon, XMarkIcon } from '@heroicons/react/24/outline'
import type { Item } from '../../db'
import { useHomeFiltersStore } from '../../store'
import {
  HomeColorFilterSection,
  HomeSizeFilterSection,
  HomeTextFilterSection,
} from './filters/HomeFilterButtons'
import { useHomeFilterSections } from './filters/useHomeFilterSections'
import { Button } from '../ui/button'

type HomeFiltersBoxProps = {
  items: Item[]
  visibleItems: Item[]
}

const HomeFiltersBox: React.FC<HomeFiltersBoxProps> = ({ items, visibleItems }) => {
  const {
    isFiltersCollapsed,
    setFiltersCollapsed,
    deselectedTags,
    deselectedMaterials,
    deselectedColors,
    deselectedSizes,
    setDeselectedTags,
    setDeselectedMaterials,
    setDeselectedColors,
    setDeselectedSizes,
    toggleTagSelection,
    toggleMaterialSelection,
    toggleColorSelection,
    toggleSizeSelection,
  } = useHomeFiltersStore()

  const {
    tagOptions,
    tagCounts,
    materialOptions,
    materialCounts,
    colorOptions,
    colorCounts,
    sizeOptions,
    sizeCounts,
    sizeTitleByValue,
    selectedTags,
    selectedMaterials,
    selectedColors,
    selectedSizes,
    totalFilterCount,
    selectedFilterCount,
  } = useHomeFilterSections({
    items,
    visibleItems,
    deselectedTags,
    deselectedMaterials,
    deselectedColors,
    deselectedSizes,
  })
  const isDrawerOpen = !isFiltersCollapsed
  const hasActiveFilters = totalFilterCount > 0 && selectedFilterCount < totalFilterCount

  React.useEffect(() => {
    if (!isDrawerOpen) {
      return
    }

    const { style } = document.body
    const originalOverflow = style.overflow
    style.overflow = 'hidden'

    return () => {
      style.overflow = originalOverflow
    }
  }, [isDrawerOpen])

  React.useEffect(() => {
    if (!isDrawerOpen) {
      return
    }

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setFiltersCollapsed(true)
      }
    }

    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [isDrawerOpen, setFiltersCollapsed])

  const handleResetFilters = () => {
    setDeselectedTags([])
    setDeselectedMaterials([])
    setDeselectedColors([])
    setDeselectedSizes([])
  }

  return (
    <div data-test-id="home-filters-section" className="shrink-0">
      <Button
        type="button"
        variant="outline"
        data-test-id="home-filters-toggle"
        data-filters-active={hasActiveFilters ? 'true' : 'false'}
        aria-expanded={isDrawerOpen}
        aria-haspopup="dialog"
        aria-controls="home-filters-drawer"
        aria-label={isDrawerOpen ? 'Close filters' : 'Open filters'}
        title="Filters"
        onClick={() => setFiltersCollapsed(isDrawerOpen)}
        className={`inline-flex h-12 w-12 items-center justify-center rounded-full border shadow-sm transition-colors ${
          isDrawerOpen
            ? hasActiveFilters
              ? 'border-blue-300 bg-blue-50 text-blue-700 dark:border-blue-800 dark:bg-blue-950/60 dark:text-blue-200'
              : 'border-slate-300 bg-slate-100 text-slate-800 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100'
            : hasActiveFilters
              ? 'border-blue-200 bg-blue-50 text-blue-700 hover:border-blue-300 hover:bg-blue-100 dark:border-blue-900 dark:bg-blue-950/50 dark:text-blue-200 dark:hover:border-blue-800 dark:hover:bg-blue-950/70'
            : 'border-slate-200 bg-white text-slate-700 hover:border-slate-300 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:border-slate-600 dark:hover:bg-slate-800'
        }`}
      >
        <AdjustmentsHorizontalIcon className="h-4 w-4" aria-hidden="true" />
      </Button>

      {isDrawerOpen && (
        <>
          <Button
            type="button"
            variant="ghost"
            data-test-id="home-filters-backdrop"
            aria-label="Close filters"
            onClick={() => setFiltersCollapsed(true)}
            className="fixed inset-0 z-40 h-auto rounded-none bg-slate-950/50 p-0 backdrop-blur-[1px] hover:bg-slate-950/50"
          />

          <div
            id="home-filters-drawer"
            data-test-id="home-filters-drawer"
            role="dialog"
            aria-modal="true"
            aria-labelledby="home-filters-title"
            className="fixed inset-y-0 right-0 z-50 flex w-full max-w-md"
          >
            <div className="ml-auto flex h-full w-full max-w-md flex-col border-l border-slate-200 bg-white shadow-2xl dark:border-slate-800 dark:bg-slate-900">
              <div className="border-b border-slate-100 px-5 py-4 dark:border-slate-800">
                <div className="flex items-start justify-between gap-4">
                  <h3 id="home-filters-title" className="theme-heading text-base font-bold">
                    Filters
                  </h3>
                  <Button
                    type="button"
                    variant="ghost"
                    aria-label="Close filters"
                    onClick={() => setFiltersCollapsed(true)}
                    className="rounded-xl p-2 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 dark:text-slate-500 dark:hover:bg-slate-800 dark:hover:text-slate-200"
                  >
                    <XMarkIcon className="h-5 w-5" aria-hidden="true" />
                  </Button>
                </div>
                <div className="mt-2 flex items-center gap-3">
                  <p className="theme-muted-text shrink-0 text-sm">
                    Selected {selectedFilterCount} of {totalFilterCount}
                  </p>
                  <Button
                    type="button"
                    variant="link"
                    data-test-id="home-filters-reset"
                    onClick={handleResetFilters}
                    disabled={!hasActiveFilters}
                    className="h-auto p-0 text-sm font-semibold text-blue-600 transition-colors hover:text-blue-700 disabled:cursor-not-allowed disabled:text-slate-300 dark:text-blue-400 dark:hover:text-blue-300 dark:disabled:text-slate-600"
                  >
                    Reset
                  </Button>
                </div>
              </div>

              <div className="flex-1 space-y-4 overflow-y-auto px-5 py-5">
                {totalFilterCount === 0 && (
                  <p className="rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-4 py-6 text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-400">
                    Filters will appear once you add items with tags, materials, colors, or sizes.
                  </p>
                )}

                {tagOptions.length > 0 && (
                  <HomeTextFilterSection
                    title="Tags"
                    options={tagOptions}
                    counts={tagCounts}
                    selectedValues={selectedTags}
                    testIdPrefix="filter-tags"
                    onSelectAll={() => setDeselectedTags([])}
                    onSelectNone={() => setDeselectedTags(tagOptions)}
                    onToggle={toggleTagSelection}
                  />
                )}

                {materialOptions.length > 0 && (
                  <HomeTextFilterSection
                    title="Materials"
                    options={materialOptions}
                    counts={materialCounts}
                    selectedValues={selectedMaterials}
                    testIdPrefix="filter-materials"
                    onSelectAll={() => setDeselectedMaterials([])}
                    onSelectNone={() => setDeselectedMaterials(materialOptions)}
                    onToggle={toggleMaterialSelection}
                  />
                )}

                {colorOptions.length > 0 && (
                  <HomeColorFilterSection
                    colors={colorOptions}
                    counts={colorCounts}
                    selectedValues={selectedColors}
                    onSelectAll={() => setDeselectedColors([])}
                    onSelectNone={() => setDeselectedColors(colorOptions)}
                    onToggle={toggleColorSelection}
                  />
                )}

                {sizeOptions.length > 0 && (
                  <HomeSizeFilterSection
                    sizes={sizeOptions}
                    counts={sizeCounts}
                    selectedValues={selectedSizes}
                    titleByValue={sizeTitleByValue}
                    onSelectAll={() => setDeselectedSizes([])}
                    onSelectNone={() => setDeselectedSizes(sizeOptions)}
                    onToggle={toggleSizeSelection}
                  />
                )}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  )
}

export default HomeFiltersBox
