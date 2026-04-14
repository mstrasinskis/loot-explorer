import React from 'react'
import { useNavigate } from 'react-router-dom'
import { useLiveQuery } from 'dexie-react-hooks'
import { db } from '../db'
import { ITEM_SIZE_OPTIONS } from './itemFormSchema'
import { ITEM_SIZES, type ItemSize } from '../itemSize'
import { useHomeFiltersStore } from '../store'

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
        ? 'bg-blue-600 text-white'
        : 'bg-slate-100 text-slate-500 hover:bg-slate-200'
    }`}
  >
    <span>{label}</span>
    <span className={`ml-1 text-[10px] ${selected ? 'text-blue-200' : 'text-slate-400'}`}>{count}</span>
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

const HomeItemList: React.FC = () => {
  const navigate = useNavigate()
  const items = useLiveQuery(() => db.items.toArray())
  const {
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

  const deleteItem = async (id: string) => {
    await db.items.delete(id)
  }

  const tagOptions = React.useMemo(() => {
    const values = items?.flatMap((item) => item.tags.map(normalizeFilterValue)) ?? []
    return Array.from(new Set(values)).filter((value) => value !== '').sort()
  }, [items])

  const tagCounts = React.useMemo(() => {
    const counts = new Map<string, number>()
    for (const item of items ?? []) {
      const uniqueTags = new Set(item.tags.map(normalizeFilterValue).filter((value) => value !== ''))
      for (const tag of uniqueTags) {
        counts.set(tag, (counts.get(tag) ?? 0) + 1)
      }
    }
    return counts
  }, [items])

  const materialOptions = React.useMemo(() => {
    const values = items?.map((item) => normalizeFilterValue(item.material || '')) ?? []
    return Array.from(new Set(values)).filter((value) => value !== '').sort()
  }, [items])

  const materialCounts = React.useMemo(() => {
    const counts = new Map<string, number>()
    for (const item of items ?? []) {
      const material = normalizeFilterValue(item.material || '')
      if (material !== '') {
        counts.set(material, (counts.get(material) ?? 0) + 1)
      }
    }
    return counts
  }, [items])

  const colorOptions = React.useMemo(() => {
    const values = items?.map((item) => normalizeFilterValue(item.color || '')) ?? []
    return Array.from(new Set(values)).filter((value) => value !== '').sort()
  }, [items])

  const colorCounts = React.useMemo(() => {
    const counts = new Map<string, number>()
    for (const item of items ?? []) {
      const color = normalizeFilterValue(item.color || '')
      if (color !== '') {
        counts.set(color, (counts.get(color) ?? 0) + 1)
      }
    }
    return counts
  }, [items])

  const sizeCounts = React.useMemo(() => {
    const counts = new Map<ItemSize, number>()
    for (const item of items ?? []) {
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

  const filteredItems = React.useMemo(() => {
    const sourceItems = items ?? []
    return sourceItems.filter((item) => {
      const normalizedTags = item.tags.map(normalizeFilterValue)
      const normalizedMaterial = normalizeFilterValue(item.material || '')
      const normalizedColor = normalizeFilterValue(item.color || '')
      const normalizedSize = (item.size || '').toUpperCase()

      const matchesTag = normalizedTags.some((tag) => selectedTags.has(tag))
      const matchesMaterial = selectedMaterials.has(normalizedMaterial)
      const matchesColor = selectedColors.has(normalizedColor)
      const matchesSize = selectedSizes.has(normalizedSize as ItemSize)

      return matchesTag && matchesMaterial && matchesColor && matchesSize
    })
  }, [items, selectedTags, selectedMaterials, selectedColors, selectedSizes])

  const totalItemsCount = items?.length ?? 0
  const visibleItemsCount = filteredItems.length

  return (
    <section className="space-y-6">
      <div data-test-id="home-filters-section" className="bg-white rounded-2xl border border-slate-100 p-4 space-y-3">
        <h3 className="text-sm font-bold text-slate-700">Filters</h3>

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
                <FilterButton
                  key={color}
                  selected={selectedColors.has(color)}
                  label={color}
                  count={colorCounts.get(color) ?? 0}
                  testId={`filter-color-${toFilterTestIdPart(color)}`}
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
      </div>

      <div className="flex justify-between items-center">
        <h2 className="text-2xl font-bold text-slate-800">Your Belongings</h2>
        <span data-test-id="filters-summary" className="text-xs font-medium text-slate-400">
          {visibleItemsCount}/{totalItemsCount}
        </span>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4">
        {filteredItems.map(item => (
          <div
            key={item.id}
            onClick={() => navigate(`/item/${item.id}`)}
            data-test-id={`item-card-${item.id}`}
            className="group bg-white rounded-2xl shadow-sm border border-slate-100 overflow-hidden hover:shadow-md transition-all duration-300 cursor-pointer active:scale-95"
          >
            <div className="aspect-square bg-slate-100 relative overflow-hidden">
              {item.photo ? (
                <img
                  src={item.photo}
                  alt={item.name}
                  className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500"
                />
              ) : (
                <div className="w-full h-full flex items-center justify-center text-slate-300">
                  <span className="text-4xl">📦</span>
                </div>
              )}
              <button
                onClick={(e) => {
                  e.stopPropagation()
                  if (confirm('Delete this item?')) void deleteItem(item.id)
                }}
                className="absolute top-2 right-2 p-2 bg-white/90 hover:bg-red-500 hover:text-white rounded-full shadow-sm opacity-0 group-hover:opacity-100 transition-all duration-200"
              >
                <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>
            <div className="p-3 space-y-2">
              <h3 data-test-id={`item-name-${item.id}`} className="font-bold text-slate-800 truncate text-sm">{item.name}</h3>
              {item.description && (
                <p data-test-id={`item-description-${item.id}`} className="text-[11px] text-slate-500 line-clamp-2 leading-snug">
                  {item.description}
                </p>
              )}

              <div className="flex flex-wrap gap-1">
                {item.tags.map(tag => (
                  <span key={tag} className="text-[9px] bg-slate-100 text-slate-500 px-1.5 py-0.5 rounded-md uppercase font-bold tracking-wider">
                    {tag}
                  </span>
                ))}
              </div>

              <div className="grid grid-cols-2 gap-y-1 gap-x-2 text-[10px] border-t border-slate-50 pt-2">
                <div className="flex flex-col">
                  <span className="text-slate-400 font-medium uppercase tracking-tighter">Size</span>
                  <span data-test-id={`item-size-${item.id}`} className="text-slate-700 font-semibold truncate">{item.size || 'N/A'}</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-slate-400 font-medium uppercase tracking-tighter">Color</span>
                  <span data-test-id={`item-color-${item.id}`} className="text-slate-700 font-semibold truncate capitalize">{item.color || 'N/A'}</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-slate-400 font-medium uppercase tracking-tighter">Material</span>
                  <span className="text-slate-700 font-semibold truncate capitalize">{item.material || 'N/A'}</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-slate-400 font-medium uppercase tracking-tighter">Weight</span>
                  <span data-test-id={`item-weight-${item.id}`} className="text-slate-700 font-semibold">{item.weight ? `${item.weight} kg` : 'N/A'}</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-slate-400 font-medium uppercase tracking-tighter">Price</span>
                  <span data-test-id={`item-price-${item.id}`} className="text-slate-700 font-semibold">${item.purchasePrice?.toFixed(2) || '0.00'}</span>
                </div>
              </div>

              <div className="text-[9px] text-slate-300 font-medium pt-1">
                {new Date(item.purchaseDate).toLocaleDateString()}
              </div>
            </div>
          </div>
        ))}
      </div>

      {filteredItems.length === 0 && (
        <div data-test-id="empty-state" className="text-center py-20 bg-white rounded-3xl border-2 border-dashed border-slate-200">
          <p className="text-slate-400 font-medium text-lg">No items found. Start by taking a photo!</p>
        </div>
      )}
    </section>
  )
}

export default HomeItemList
