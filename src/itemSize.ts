export const ITEM_SIZES = ['XS', 'S', 'M', 'L', 'XL'] as const

export type ItemSize = (typeof ITEM_SIZES)[number]

export const DEFAULT_ITEM_SIZE: ItemSize = 'M'

export const ITEM_SIZE_DISPLAY_NAMES: Readonly<Record<ItemSize, string>> = {
  XS: 'Extra Small',
  S: 'Small',
  M: 'Medium',
  L: 'Large',
  XL: 'Extra Large',
}

const ITEM_SIZE_SET: ReadonlySet<string> = new Set(ITEM_SIZES)

export const isItemSize = (value: unknown): value is ItemSize => {
  return typeof value === 'string' && ITEM_SIZE_SET.has(value)
}

export const getItemSizeDisplayName = (value: unknown): string => {
  if (typeof value !== 'string') {
    return ''
  }

  const normalizedValue = value.toUpperCase()
  if (!isItemSize(normalizedValue)) {
    return value
  }

  return ITEM_SIZE_DISPLAY_NAMES[normalizedValue]
}

export const getItemSizeSearchTerms = (value: unknown): string[] => {
  if (typeof value !== 'string') {
    return []
  }

  const normalizedValue = value.toUpperCase()
  if (!isItemSize(normalizedValue)) {
    return [value]
  }

  return [normalizedValue, ITEM_SIZE_DISPLAY_NAMES[normalizedValue]]
}
