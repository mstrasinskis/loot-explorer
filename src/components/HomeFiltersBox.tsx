import React from 'react'
import { FunnelIcon, XMarkIcon } from '@heroicons/react/24/outline'
import type { Item } from '../db'
import { ITEM_SIZE_OPTIONS } from './itemFormSchema'
import { getItemSizeDisplayName, ITEM_SIZES, type ItemSize } from '../itemSize'
import { useHomeFiltersStore } from '../store'
import ColorSwatch from './ColorSwatch'
import { ITEM_COLORS, isItemColor, toColorTestIdPart, type ItemColor } from '../itemColor'

const normalizeFilterValue = (value: string): string => value.trim().toLowerCase()

const toFilterTestIdPart = (value: string): string => (
  value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)/g, '')
)

const isItemSize = (value: string): value is ItemSize => {
  return (ITEM_SIZES as readonly string[]).includes(value)
}

const buildSelectedSet = (allValues: readonly string[], deselectedValues: readonly string[]): Set<string> => {
  return new Set(allValues.filter((value) => !deselectedValues.includes(value)))
}

type FilterButtonProps = {
  selected: boolean
  label: string
  count: number
  testId: string
  title?: string
  onClick: () => void
}

const FilterButton: React.FC<FilterButtonProps> = ({ selected, label, count, testId, title, onClick }) => (
  <button
    type="button"
    onClick={onClick}
    data-test-id={testId}
    title={title}
    className={`px-2.5 py-1 rounded-full text-[11px] font-bold tracking-wide transition-colors ${
      selected
        ? 'bg-slate-300 text-slate-800 dark:bg-slate-700 dark:text-slate-100'
        : 'bg-slate-100 text-slate-500 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700'
    }`}
  >
    <span>{label}</span>
    <span className={`ml-1 text-[10px] ${selected ? 'text-slate-600 dark:text-slate-300' : 'text-slate-400 dark:text-slate-500'}`}>{count}</span>
  </button>
)

type ColorFilterButtonProps = {
  selected: boolean
  color: ItemColor
  count: number
  testId: string
  onClick: () => void
}

const ColorFilterButton: React.FC<ColorFilterButtonProps> = ({
  selected,
  color,
  count,
  testId,
  onClick,
}) => (
  <button
    type="button"
    onClick={onClick}
    data-test-id={testId}
    title={color}
    className={`inline-flex items-center gap-1.5 px-2 py-1 rounded-full text-[11px] font-bold tracking-wide transition-colors ${
      selected
        ? 'bg-slate-300 text-slate-800 dark:bg-slate-700 dark:text-slate-100'
        : 'bg-slate-100 text-slate-500 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700'
    }`}
  >
    <ColorSwatch color={color} className="h-3.5 w-3.5" />
    <span className={`${selected ? 'text-slate-600 dark:text-slate-300' : 'text-slate-400 dark:text-slate-500'}`}>{count}</span>
  </button>
)

type FilterGroupHeaderProps = {
  title: string
  onSelectAll: () => void
  onSelectNone: () => void
  testIdPrefix: string
}

const FilterGroupHeader: React.FC<FilterGroupHeaderProps> = ({
  title,
  onSelectAll,
  onSelectNone,
  testIdPrefix,
}) => (
  <div className="flex items-center justify-between gap-2">
    <p className="theme-subtle-text text-[11px] font-semibold uppercase tracking-wider">{title}</p>
    <div className="flex items-center gap-1">
      <button
        type="button"
        onClick={onSelectAll}
        data-test-id={`${testIdPrefix}-select-all`}
        className="text-[10px] font-bold uppercase tracking-wider text-blue-600 hover:text-blue-700 dark:text-blue-400 dark:hover:text-blue-300"
      >
        All
      </button>
      <span className="text-[10px] text-slate-300 dark:text-slate-600">/</span>
      <button
        type="button"
        onClick={onSelectNone}
        data-test-id={`${testIdPrefix}-select-none`}
        className="text-[10px] font-bold uppercase tracking-wider text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200"
      >
        None
      </button>
    </div>
  </div>
)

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

  const tagOptions = React.useMemo(() => {
    const values = items.flatMap((item) => item.tags.map(normalizeFilterValue))
    return Array.from(new Set(values)).filter((value) => value !== '').sort()
  }, [items])

  const tagCounts = React.useMemo(() => {
    const counts = new Map<string, number>()
    for (const item of visibleItems) {
      const uniqueTags = new Set(item.tags.map(normalizeFilterValue).filter((value) => value !== ''))
      for (const tag of uniqueTags) {
        counts.set(tag, (counts.get(tag) ?? 0) + 1)
      }
    }
    return counts
  }, [visibleItems])

  const materialOptions = React.useMemo(() => {
    const values = items.map((item) => normalizeFilterValue(item.material || ''))
    return Array.from(new Set(values)).filter((value) => value !== '').sort()
  }, [items])

  const materialCounts = React.useMemo(() => {
    const counts = new Map<string, number>()
    for (const item of visibleItems) {
      const material = normalizeFilterValue(item.material || '')
      if (material !== '') {
        counts.set(material, (counts.get(material) ?? 0) + 1)
      }
    }
    return counts
  }, [visibleItems])

  const colorCounts = React.useMemo(() => {
    const counts = new Map<ItemColor, number>()
    for (const item of visibleItems) {
      const color = normalizeFilterValue(item.color || '')
      if (isItemColor(color)) {
        counts.set(color, (counts.get(color) ?? 0) + 1)
      }
    }
    return counts
  }, [visibleItems])

  const colorOptions = React.useMemo(
    () => {
      const availableColors = new Set<ItemColor>()
      for (const item of items) {
        const color = normalizeFilterValue(item.color || '')
        if (isItemColor(color)) {
          availableColors.add(color)
        }
      }

      return ITEM_COLORS.filter((color) => availableColors.has(color))
    },
    [items]
  )

  const sizeCounts = React.useMemo(() => {
    const counts = new Map<ItemSize, number>()
    for (const item of visibleItems) {
      const size = (item.size || '').toUpperCase()
      if (isItemSize(size)) {
        counts.set(size, (counts.get(size) ?? 0) + 1)
      }
    }
    return counts
  }, [visibleItems])

  const sizeOptions = React.useMemo(
    () => {
      const availableSizes = new Set<ItemSize>()
      for (const item of items) {
        const size = (item.size || '').toUpperCase()
        if (isItemSize(size)) {
          availableSizes.add(size)
        }
      }

      return ITEM_SIZE_OPTIONS.filter((option) => availableSizes.has(option.value)).map((option) => option.value)
    },
    [items]
  )

  const sizeTitleByValue = React.useMemo(
    () => new Map<ItemSize, string>(ITEM_SIZE_OPTIONS.map((option) => [option.value, option.label])),
    []
  )

  const selectedTags = React.useMemo(
    () => buildSelectedSet(tagOptions, deselectedTags),
    [tagOptions, deselectedTags]
  )
  const selectedMaterials = React.useMemo(
    () => buildSelectedSet(materialOptions, deselectedMaterials),
    [materialOptions, deselectedMaterials]
  )
  const selectedColors = React.useMemo(
    () => buildSelectedSet(colorOptions, deselectedColors),
    [colorOptions, deselectedColors]
  )
  const selectedSizes = React.useMemo(
    () => new Set(sizeOptions.filter((value) => !deselectedSizes.includes(value))),
    [sizeOptions, deselectedSizes]
  )

  const totalFilterCount = tagOptions.length + materialOptions.length + colorOptions.length + sizeOptions.length
  const selectedFilterCount = selectedTags.size + selectedMaterials.size + selectedColors.size + selectedSizes.size
  const isDrawerOpen = !isFiltersCollapsed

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

  return (
    <div data-test-id="home-filters-section" className="shrink-0">
      <button
        type="button"
        data-test-id="home-filters-toggle"
        aria-expanded={isDrawerOpen}
        aria-haspopup="dialog"
        aria-controls="home-filters-drawer"
        aria-label={isDrawerOpen ? 'Close filters' : 'Open filters'}
        onClick={() => setFiltersCollapsed(isDrawerOpen)}
        className={`inline-flex h-full items-center gap-2 rounded-2xl border px-3.5 py-3 text-sm font-semibold shadow-sm transition-colors ${
          isDrawerOpen
            ? 'border-slate-300 bg-slate-100 text-slate-800 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100'
            : 'border-slate-200 bg-white text-slate-700 hover:border-slate-300 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:border-slate-600 dark:hover:bg-slate-800'
        }`}
      >
        <FunnelIcon className="h-4 w-4" aria-hidden="true" />
        <span>Filters</span>
        <span className="rounded-full bg-slate-200 px-2 py-0.5 text-xs font-bold text-slate-600 dark:bg-slate-700 dark:text-slate-200">
          {selectedFilterCount}/{totalFilterCount}
        </span>
      </button>

      {isDrawerOpen && (
        <>
          <button
            type="button"
            data-test-id="home-filters-backdrop"
            aria-label="Close filters"
            onClick={() => setFiltersCollapsed(true)}
            className="fixed inset-0 z-40 bg-slate-950/50 backdrop-blur-[1px]"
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
              <div className="flex items-start justify-between gap-4 border-b border-slate-100 px-5 py-4 dark:border-slate-800">
                <div className="space-y-1">
                  <h3 id="home-filters-title" className="theme-heading text-base font-bold">
                    Filters
                  </h3>
                  <p className="theme-muted-text text-sm">
                    Selected {selectedFilterCount} of {totalFilterCount}
                  </p>
                </div>
                <button
                  type="button"
                  aria-label="Close filters"
                  onClick={() => setFiltersCollapsed(true)}
                  className="rounded-xl p-2 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 dark:text-slate-500 dark:hover:bg-slate-800 dark:hover:text-slate-200"
                >
                  <XMarkIcon className="h-5 w-5" aria-hidden="true" />
                </button>
              </div>

              <div className="flex-1 space-y-4 overflow-y-auto px-5 py-5">
                {totalFilterCount === 0 && (
                  <p className="rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-4 py-6 text-sm text-slate-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-400">
                    Filters will appear once you add items with tags, materials, colors, or sizes.
                  </p>
                )}

                {tagOptions.length > 0 && (
                  <div className="space-y-1">
                    <FilterGroupHeader
                      title="Tags"
                      testIdPrefix="filter-tags"
                      onSelectAll={() => setDeselectedTags([])}
                      onSelectNone={() => setDeselectedTags(tagOptions)}
                    />
                    <div className="flex flex-wrap gap-2">
                      {tagOptions.map((tag) => (
                        <FilterButton
                          key={tag}
                          selected={selectedTags.has(tag)}
                          label={tag}
                          count={tagCounts.get(tag) ?? 0}
                          testId={`filter-tag-${toFilterTestIdPart(tag)}`}
                          onClick={() => toggleTagSelection(tag)}
                        />
                      ))}
                    </div>
                  </div>
                )}

                {materialOptions.length > 0 && (
                  <div className="space-y-1">
                    <FilterGroupHeader
                      title="Materials"
                      testIdPrefix="filter-materials"
                      onSelectAll={() => setDeselectedMaterials([])}
                      onSelectNone={() => setDeselectedMaterials(materialOptions)}
                    />
                    <div className="flex flex-wrap gap-2">
                      {materialOptions.map((material) => (
                        <FilterButton
                          key={material}
                          selected={selectedMaterials.has(material)}
                          label={material}
                          count={materialCounts.get(material) ?? 0}
                          testId={`filter-material-${toFilterTestIdPart(material)}`}
                          onClick={() => toggleMaterialSelection(material)}
                        />
                      ))}
                    </div>
                  </div>
                )}

                {colorOptions.length > 0 && (
                  <div className="space-y-1">
                    <FilterGroupHeader
                      title="Colors"
                      testIdPrefix="filter-colors"
                      onSelectAll={() => setDeselectedColors([])}
                      onSelectNone={() => setDeselectedColors(colorOptions)}
                    />
                    <div className="flex flex-wrap gap-2">
                      {colorOptions.map((color) => (
                        <ColorFilterButton
                          key={color}
                          selected={selectedColors.has(color)}
                          color={color}
                          count={colorCounts.get(color) ?? 0}
                          testId={`filter-color-${toColorTestIdPart(color)}`}
                          onClick={() => toggleColorSelection(color)}
                        />
                      ))}
                    </div>
                  </div>
                )}

                {sizeOptions.length > 0 && (
                  <div className="space-y-1">
                    <FilterGroupHeader
                      title="Sizes"
                      testIdPrefix="filter-sizes"
                      onSelectAll={() => setDeselectedSizes([])}
                      onSelectNone={() => setDeselectedSizes(sizeOptions)}
                    />
                    <div className="flex flex-wrap gap-2">
                      {sizeOptions.map((size) => (
                        <FilterButton
                          key={size}
                          selected={selectedSizes.has(size)}
                          label={getItemSizeDisplayName(size)}
                          count={sizeCounts.get(size) ?? 0}
                          title={sizeTitleByValue.get(size)}
                          testId={`filter-size-${toFilterTestIdPart(size)}`}
                          onClick={() => toggleSizeSelection(size)}
                        />
                      ))}
                    </div>
                  </div>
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
