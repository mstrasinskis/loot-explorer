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
import {
  Drawer,
  DrawerClose,
  DrawerContent,
  DrawerHeader,
  DrawerTitle,
  DrawerTrigger,
} from '../ui/drawer'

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

  const handleResetFilters = () => {
    setDeselectedTags([])
    setDeselectedMaterials([])
    setDeselectedColors([])
    setDeselectedSizes([])
  }

  return (
    <div data-test-id="home-filters-section" className="shrink-0">
      <Drawer
        open={isDrawerOpen}
        onOpenChange={(open) => setFiltersCollapsed(!open)}
        direction="right"
      >
        <DrawerTrigger asChild>
          <Button type="button"
            variant="outline"
            data-test-id="home-filters-toggle"
            data-filters-active={hasActiveFilters ? 'true' : 'false'}
            aria-expanded={isDrawerOpen}
            aria-haspopup="dialog"
            aria-controls="home-filters-drawer"
            aria-label={isDrawerOpen ? 'Close filters' : 'Open filters'}
            title="Filters">
            <AdjustmentsHorizontalIcon className="h-4 w-4" aria-hidden="true" />
          </Button>
        </DrawerTrigger>

        <DrawerContent
          id="home-filters-drawer"
          data-test-id="home-filters-drawer"
          aria-describedby={undefined}
          className="z-50 w-full max-w-md border-l border-slate-200 bg-white p-0 shadow-2xl dark:border-slate-800 dark:bg-slate-900 sm:max-w-md"
        >
          <div className="flex h-full w-full flex-col">
            <DrawerHeader className="border-b border-slate-100 px-5 py-4 dark:border-slate-800">
              <div className="flex items-start justify-between gap-4">
                <DrawerTitle className="theme-heading text-base font-bold">
                  Filters
                </DrawerTitle>
                <DrawerClose asChild>
                  <Button type="button"
                    aria-label="Close filters"
                    variant="ghost" size="icon">
                    <XMarkIcon className="h-5 w-5" aria-hidden="true" />
                  </Button>
                </DrawerClose>
              </div>
              <div className="mt-2 flex items-center gap-3">
                <p className="theme-muted-text shrink-0 text-sm">
                  Selected {selectedFilterCount} of {totalFilterCount}
                </p>
                <Button type="button"
                  data-test-id="home-filters-reset"
                  onClick={handleResetFilters}
                  disabled={!hasActiveFilters}
                  variant="link">
                  Reset
                </Button>
              </div>
            </DrawerHeader>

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
        </DrawerContent>
      </Drawer>
    </div>
  )
}

export default HomeFiltersBox
