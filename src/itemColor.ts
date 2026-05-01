import type React from 'react'

export const ITEM_COLORS = [
  'red',
  'orange',
  'yellow',
  'green',
  'blue',
  'purple',
  'pink',
  'brown',
  'navy',
  'olive',
  'maroon',
  'black',
  'white',
  'gray',
  'beige',
  'silver',
  'gold',
  'rose gold',
  'transparent',
  'black and white',
  'multicolor',
] as const

export type ItemColor = (typeof ITEM_COLORS)[number]

export const DEFAULT_ITEM_COLOR: ItemColor = 'multicolor'

const ITEM_COLOR_SET: ReadonlySet<string> = new Set(ITEM_COLORS)

export const isItemColor = (value: string): value is ItemColor => ITEM_COLOR_SET.has(value)

export const normalizeItemColor = (
  value: unknown,
  fallback: ItemColor = DEFAULT_ITEM_COLOR,
): ItemColor => {
  if (typeof value !== 'string') {
    return fallback
  }

  const normalized = value.trim().toLowerCase()
  if (!isItemColor(normalized)) {
    return fallback
  }

  return normalized
}

const ITEM_COLOR_SWATCH_STYLE_BY_COLOR: Record<ItemColor, React.CSSProperties> = {
  red: { background: '#dc2626', borderColor: '#991b1b' },
  orange: { background: '#ea580c', borderColor: '#c2410c' },
  yellow: { background: '#facc15', borderColor: '#ca8a04' },
  green: { background: '#16a34a', borderColor: '#166534' },
  blue: { background: '#2563eb', borderColor: '#1d4ed8' },
  purple: { background: '#9333ea', borderColor: '#7e22ce' },
  pink: { background: '#ec4899', borderColor: '#be185d' },
  brown: { background: '#92400e', borderColor: '#78350f' },
  navy: { background: '#1e3a8a', borderColor: '#1e40af' },
  olive: { background: '#4d7c0f', borderColor: '#3f6212' },
  maroon: { background: '#7f1d1d', borderColor: '#991b1b' },
  black: { background: '#0f172a', borderColor: '#020617' },
  white: { background: '#ffffff', borderColor: '#94a3b8' },
  gray: { background: '#6b7280', borderColor: '#4b5563' },
  beige: { background: '#d6c7a1', borderColor: '#b4a178' },
  silver: { background: '#cbd5e1', borderColor: '#94a3b8' },
  gold: { background: '#eab308', borderColor: '#a16207' },
  'rose gold': { background: '#b76e79', borderColor: '#9f5560' },
  transparent: { background: 'transparent', borderColor: '#475569' },
  'black and white': {
    background: 'linear-gradient(90deg, #0f172a 0 50%, #ffffff 50% 100%)',
    borderColor: '#64748b',
  },
  multicolor: {
    background: 'conic-gradient(#ef4444, #f97316, #eab308, #22c55e, #3b82f6, #a855f7, #ef4444)',
    borderColor: '#64748b',
  },
}

const ITEM_COLOR_SWATCH_DARK_BORDER_COLOR_BY_COLOR: Record<ItemColor, string> = {
  red: '#fca5a5',
  orange: '#fdba74',
  yellow: '#fde047',
  green: '#86efac',
  blue: '#93c5fd',
  purple: '#d8b4fe',
  pink: '#f9a8d4',
  brown: '#d6a677',
  navy: '#93c5fd',
  olive: '#bef264',
  maroon: '#fca5a5',
  black: '#cbd5e1',
  white: '#ffffff',
  gray: '#d1d5db',
  beige: '#f5e7c2',
  silver: '#e2e8f0',
  gold: '#fcd34d',
  'rose gold': '#fbcfe8',
  transparent: '#cbd5e1',
  'black and white': '#e2e8f0',
  multicolor: '#e2e8f0',
}

type ItemColorSwatchDisplayStyle = React.CSSProperties & {
  '--swatch-border-color'?: string
  '--swatch-border-color-dark'?: string
}

export const getItemColorSwatchStyle = (
  value: unknown,
  fallback?: ItemColor,
): React.CSSProperties => ITEM_COLOR_SWATCH_STYLE_BY_COLOR[normalizeItemColor(value, fallback)]

export const getItemColorSwatchDisplayStyle = (
  value: unknown,
  fallback?: ItemColor,
): ItemColorSwatchDisplayStyle => {
  const normalizedColor = normalizeItemColor(value, fallback)
  const baseStyle = ITEM_COLOR_SWATCH_STYLE_BY_COLOR[normalizedColor]

  return {
    background: baseStyle.background,
    '--swatch-border-color': baseStyle.borderColor as string,
    '--swatch-border-color-dark': ITEM_COLOR_SWATCH_DARK_BORDER_COLOR_BY_COLOR[normalizedColor],
  }
}

export const ITEM_COLOR_HEX: Record<ItemColor, string> = {
  red:              '#dc2626',
  orange:           '#ea580c',
  yellow:           '#facc15',
  green:            '#16a34a',
  blue:             '#2563eb',
  purple:           '#9333ea',
  pink:             '#ec4899',
  brown:            '#92400e',
  navy:             '#1e3a8a',
  olive:            '#4d7c0f',
  maroon:           '#7f1d1d',
  black:            '#0f172a',
  white:            '#e2e8f0',
  gray:             '#6b7280',
  beige:            '#d6c7a1',
  silver:           '#cbd5e1',
  gold:             '#eab308',
  'rose gold':      '#b76e79',
  transparent:      '#94a3b8',
  'black and white':'#475569',
  multicolor:       '#a855f7',
}

export const toColorTestIdPart = (value: string): string => (
  value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)/g, '')
)
