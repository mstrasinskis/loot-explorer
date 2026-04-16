import React from 'react'
import type { Item } from '../db'
import { ITEM_SIZE_OPTIONS } from './itemFormSchema'
import { ITEM_SIZES, type ItemSize } from '../itemSize'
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
        ? 'bg-slate-300 text-slate-800'
        : 'bg-slate-100 text-slate-500 hover:bg-slate-200'
    }`}
  >
    <span>{label}</span>
    <span className={`ml-1 text-[10px] ${selected ? 'text-slate-600' : 'text-slate-400'}`}>{count}</span>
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
        ? 'bg-slate-300 text-slate-800'
        : 'bg-slate-100 text-slate-500 hover:bg-slate-200'
    }`}
  >
    <ColorSwatch color={color} className="h-3.5 w-3.5" />
    <span className={`${selected ? 'text-slate-600' : 'text-slate-400'}`}>{count}</span>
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
    <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">{title}</p>
    <div className="flex items-center gap-1">
      <button
        type="button"
        onClick={onSelectAll}
        data-test-id={`${testIdPrefix}-select-all`}
        className="text-[10px] font-bold uppercase tracking-wider text-blue-600 hover:text-blue-700"
      >
        All
      </button>
      <span className="text-slate-300 text-[10px]">/</span>
      <button
        type="button"
        onClick={onSelectNone}
        data-test-id={`${testIdPrefix}-select-none`}
        className="text-[10px] font-bold uppercase tracking-wider text-slate-500 hover:text-slate-700"
      >
        None
      </button>
    </div>
  </div>
)

type HomeFiltersBoxProps = {
  items: Item[]
}

const HomeFiltersBox: React.FC<HomeFiltersBoxProps> = ({ items }) => {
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
    for (const item of items) {
      const uniqueTags = new Set(item.tags.map(normalizeFilterValue).filter((value) => value !== ''))
      for (const tag of uniqueTags) {
        counts.set(tag, (counts.get(tag) ?? 0) + 1)
      }
    }
    return counts
  }, [items])

  const materialOptions = React.useMemo(() => {
    const values = items.map((item) => normalizeFilterValue(item.material || ''))
    return Array.from(new Set(values)).filter((value) => value !== '').sort()
  }, [items])

  const materialCounts = React.useMemo(() => {
    const counts = new Map<string, number>()
    for (const item of items) {
      const material = normalizeFilterValue(item.material || '')
      if (material !== '') {
        counts.set(material, (counts.get(material) ?? 0) + 1)
      }
    }
    return counts
  }, [items])

  const colorCounts = React.useMemo(() => {
    const counts = new Map<ItemColor, number>()
    for (const item of items) {
      const color = normalizeFilterValue(item.color || '')
      if (isItemColor(color)) {
        counts.set(color, (counts.get(color) ?? 0) + 1)
      }
    }
    return counts
  }, [items])

  const colorOptions = React.useMemo(
    () => ITEM_COLORS.filter((color) => colorCounts.has(color)),
    [colorCounts]
  )

  const sizeCounts = React.useMemo(() => {
    const counts = new Map<ItemSize, number>()
    for (const item of items) {
      const size = (item.size || '').toUpperCase()
      if (isItemSize(size)) {
        counts.set(size, (counts.get(size) ?? 0) + 1)
      }
    }
    return counts
  }, [items])

  const sizeOptions = React.useMemo(
    () => ITEM_SIZE_OPTIONS.filter((option) => sizeCounts.has(option.value)).map((option) => option.value),
    [sizeCounts]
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

  return (
    <div data-test-id="home-filters-section" className="bg-white rounded-2xl border border-slate-100 p-4 space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-bold text-slate-700">Filters</h3>
        <button
          type="button"
          data-test-id="home-filters-toggle"
          aria-expanded={!isFiltersCollapsed}
          aria-label={isFiltersCollapsed ? 'Expand filters' : 'Collapse filters'}
          onClick={() => setFiltersCollapsed(!isFiltersCollapsed)}
          className="p-1 rounded-md text-slate-500 hover:text-slate-700 hover:bg-slate-100 transition-colors"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
            className="h-4 w-4"
          >
            {isFiltersCollapsed ? (
              <path d="m6 9 6 6 6-6" />
            ) : (
              <path d="m18 15-6-6-6 6" />
            )}
          </svg>
        </button>
      </div>

      {!isFiltersCollapsed && (
        <>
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
                    label={size}
                    count={sizeCounts.get(size) ?? 0}
                    title={sizeTitleByValue.get(size)}
                    testId={`filter-size-${toFilterTestIdPart(size)}`}
                    onClick={() => toggleSizeSelection(size)}
                  />
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  )
}

export default HomeFiltersBox
