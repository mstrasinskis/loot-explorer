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

export const getItemColorSwatchStyle = (
  value: unknown,
  fallback?: ItemColor,
): React.CSSProperties => ITEM_COLOR_SWATCH_STYLE_BY_COLOR[normalizeItemColor(value, fallback)]

export const toColorTestIdPart = (value: string): string => (
  value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)/g, '')
)
