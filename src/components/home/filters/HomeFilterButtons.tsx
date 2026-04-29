import type React from 'react'
import { getItemSizeDisplayName, type ItemSize } from '../../../itemSize'
import type { ItemColor } from '../../../itemColor'
import { toColorTestIdPart } from '../../../itemColor'
import ColorSwatch from '../../item/ColorSwatch'
import { toFilterTestIdPart } from './useHomeFilterSections'
import { Button } from '../../ui/button'

type FilterButtonProps = {
  selected: boolean
  label: string
  count: number
  testId: string
  title?: string
  onClick: () => void
}

export const FilterButton: React.FC<FilterButtonProps> = ({
  selected,
  label,
  count,
  testId,
  title,
  onClick,
}) => (
  <Button
    type="button"
    variant="ghost"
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
  </Button>
)

type ColorFilterButtonProps = {
  selected: boolean
  color: ItemColor
  count: number
  onClick: () => void
}

export const ColorFilterButton: React.FC<ColorFilterButtonProps> = ({
  selected,
  color,
  count,
  onClick,
}) => (
  <Button
    type="button"
    variant="ghost"
    onClick={onClick}
    data-test-id={`filter-color-${toColorTestIdPart(color)}`}
    title={color}
    className={`inline-flex items-center gap-1.5 px-2 py-1 rounded-full text-[11px] font-bold tracking-wide transition-colors ${
      selected
        ? 'bg-slate-300 text-slate-800 dark:bg-slate-700 dark:text-slate-100'
        : 'bg-slate-100 text-slate-500 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700'
    }`}
  >
    <ColorSwatch color={color} className="h-3.5 w-3.5" />
    <span className={`${selected ? 'text-slate-600 dark:text-slate-300' : 'text-slate-400 dark:text-slate-500'}`}>{count}</span>
  </Button>
)

type FilterGroupHeaderProps = {
  title: string
  onSelectAll: () => void
  onSelectNone: () => void
  testIdPrefix: string
}

export const FilterGroupHeader: React.FC<FilterGroupHeaderProps> = ({
  title,
  onSelectAll,
  onSelectNone,
  testIdPrefix,
}) => (
  <div className="flex items-center justify-between gap-2">
    <p className="theme-subtle-text text-[11px] font-semibold uppercase tracking-wider">{title}</p>
    <div className="flex items-center gap-1">
      <Button
        type="button"
        variant="link"
        onClick={onSelectAll}
        data-test-id={`${testIdPrefix}-select-all`}
        className="h-auto p-0 text-[10px] font-bold uppercase tracking-wider text-blue-600 hover:text-blue-700 dark:text-blue-400 dark:hover:text-blue-300"
      >
        All
      </Button>
      <span className="text-[10px] text-slate-300 dark:text-slate-600">/</span>
      <Button
        type="button"
        variant="link"
        onClick={onSelectNone}
        data-test-id={`${testIdPrefix}-select-none`}
        className="h-auto p-0 text-[10px] font-bold uppercase tracking-wider text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200"
      >
        None
      </Button>
    </div>
  </div>
)

type HomeTextFilterSectionProps = {
  title: string
  options: readonly string[]
  counts: ReadonlyMap<string, number>
  selectedValues: ReadonlySet<string>
  testIdPrefix: string
  onSelectAll: () => void
  onSelectNone: () => void
  onToggle: (value: string) => void
}

export const HomeTextFilterSection: React.FC<HomeTextFilterSectionProps> = ({
  title,
  options,
  counts,
  selectedValues,
  testIdPrefix,
  onSelectAll,
  onSelectNone,
  onToggle,
}) => {
  return (
    <div className="space-y-1">
      <FilterGroupHeader
        title={title}
        testIdPrefix={testIdPrefix}
        onSelectAll={onSelectAll}
        onSelectNone={onSelectNone}
      />
      <div className="flex flex-wrap gap-2">
        {options.map((value) => (
          <FilterButton
            key={value}
            selected={selectedValues.has(value)}
            label={value}
            count={counts.get(value) ?? 0}
            testId={`${testIdPrefix.slice(0, -1)}-${toFilterTestIdPart(value)}`}
            onClick={() => onToggle(value)}
          />
        ))}
      </div>
    </div>
  )
}

type HomeColorFilterSectionProps = {
  colors: readonly ItemColor[]
  counts: ReadonlyMap<ItemColor, number>
  selectedValues: ReadonlySet<ItemColor>
  onSelectAll: () => void
  onSelectNone: () => void
  onToggle: (value: ItemColor) => void
}

export const HomeColorFilterSection: React.FC<HomeColorFilterSectionProps> = ({
  colors,
  counts,
  selectedValues,
  onSelectAll,
  onSelectNone,
  onToggle,
}) => {
  return (
    <div className="space-y-1">
      <FilterGroupHeader
        title="Colors"
        testIdPrefix="filter-colors"
        onSelectAll={onSelectAll}
        onSelectNone={onSelectNone}
      />
      <div className="flex flex-wrap gap-2">
        {colors.map((color) => (
          <ColorFilterButton
            key={color}
            selected={selectedValues.has(color)}
            color={color}
            count={counts.get(color) ?? 0}
            onClick={() => onToggle(color)}
          />
        ))}
      </div>
    </div>
  )
}

type HomeSizeFilterSectionProps = {
  sizes: readonly ItemSize[]
  counts: ReadonlyMap<ItemSize, number>
  selectedValues: ReadonlySet<ItemSize>
  titleByValue: ReadonlyMap<ItemSize, string>
  onSelectAll: () => void
  onSelectNone: () => void
  onToggle: (value: ItemSize) => void
}

export const HomeSizeFilterSection: React.FC<HomeSizeFilterSectionProps> = ({
  sizes,
  counts,
  selectedValues,
  titleByValue,
  onSelectAll,
  onSelectNone,
  onToggle,
}) => {
  return (
    <div className="space-y-1">
      <FilterGroupHeader
        title="Sizes"
        testIdPrefix="filter-sizes"
        onSelectAll={onSelectAll}
        onSelectNone={onSelectNone}
      />
      <div className="flex flex-wrap gap-2">
        {sizes.map((size) => (
          <FilterButton
            key={size}
            selected={selectedValues.has(size)}
            label={getItemSizeDisplayName(size)}
            count={counts.get(size) ?? 0}
            title={titleByValue.get(size)}
            testId={`filter-size-${toFilterTestIdPart(size)}`}
            onClick={() => onToggle(size)}
          />
        ))}
      </div>
    </div>
  )
}
