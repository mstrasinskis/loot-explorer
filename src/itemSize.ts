export const ITEM_SIZES = ['XS', 'S', 'M', 'L', 'XL'] as const

export type ItemSize = (typeof ITEM_SIZES)[number]

export const DEFAULT_ITEM_SIZE: ItemSize = 'M'
