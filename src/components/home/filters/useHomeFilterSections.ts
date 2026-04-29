import React from 'react'
import type { Item } from '../../../db'
import { ITEM_SIZE_OPTIONS } from '../../item/itemFormSchema'
import { ITEM_COLORS, isItemColor, type ItemColor } from '../../../itemColor'
import { isItemSize, type ItemSize } from '../../../itemSize'

const normalizeFilterValue = (value: string): string => value.trim().toLowerCase()

export const toFilterTestIdPart = (value: string): string => (
  value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)/g, '')
)

const buildSelectedSet = (allValues: readonly string[], deselectedValues: readonly string[]): Set<string> => {
  return new Set(allValues.filter((value) => !deselectedValues.includes(value)))
}

type UseHomeFilterSectionsParams = {
  items: Item[]
  visibleItems: Item[]
  deselectedTags: string[]
  deselectedMaterials: string[]
  deselectedColors: string[]
  deselectedSizes: ItemSize[]
}

export const useHomeFilterSections = ({
  items,
  visibleItems,
  deselectedTags,
  deselectedMaterials,
  deselectedColors,
  deselectedSizes,
}: UseHomeFilterSectionsParams) => {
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

  const colorOptions = React.useMemo(() => {
    const availableColors = new Set<ItemColor>()
    for (const item of items) {
      const color = normalizeFilterValue(item.color || '')
      if (isItemColor(color)) {
        availableColors.add(color)
      }
    }

    return ITEM_COLORS.filter((color) => availableColors.has(color))
  }, [items])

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

  const sizeOptions = React.useMemo(() => {
    const availableSizes = new Set<ItemSize>()
    for (const item of items) {
      const size = (item.size || '').toUpperCase()
      if (isItemSize(size)) {
        availableSizes.add(size)
      }
    }

    return ITEM_SIZE_OPTIONS
      .filter((option) => availableSizes.has(option.value))
      .map((option) => option.value)
  }, [items])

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
    () => new Set(colorOptions.filter((value) => !deselectedColors.includes(value))),
    [colorOptions, deselectedColors]
  )
  const selectedSizes = React.useMemo(
    () => new Set(sizeOptions.filter((value) => !deselectedSizes.includes(value))),
    [sizeOptions, deselectedSizes]
  )

  const totalFilterCount = tagOptions.length + materialOptions.length + colorOptions.length + sizeOptions.length
  const selectedFilterCount = selectedTags.size + selectedMaterials.size + selectedColors.size + selectedSizes.size

  return {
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
  }
}
