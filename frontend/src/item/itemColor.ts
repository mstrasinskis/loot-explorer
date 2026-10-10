import type React from 'react';
import type { components } from '../api/schema.gen';

/** The catalog's colors, the contract's list. */
export type ItemColor = components['schemas']['Item']['colors'][number];

/** The most colors an item has, the item API's limit. */
export const MAX_ITEM_COLORS = 3;

type ItemColorSwatch = {
  background: string;
  borderColor: string;
  // The border on the dark theme, where the light theme's would vanish.
  darkBorderColor: string;
};

// Keyed by the contract's union, so a color missing here fails `tsc`. The picker shows the colors
// in this order.
const ITEM_COLOR_SWATCHES: Record<ItemColor, ItemColorSwatch> = {
  red: { background: '#dc2626', borderColor: '#991b1b', darkBorderColor: '#fca5a5' },
  orange: { background: '#ea580c', borderColor: '#c2410c', darkBorderColor: '#fdba74' },
  yellow: { background: '#facc15', borderColor: '#ca8a04', darkBorderColor: '#fde047' },
  green: { background: '#16a34a', borderColor: '#166534', darkBorderColor: '#86efac' },
  blue: { background: '#2563eb', borderColor: '#1d4ed8', darkBorderColor: '#93c5fd' },
  purple: { background: '#9333ea', borderColor: '#7e22ce', darkBorderColor: '#d8b4fe' },
  pink: { background: '#ec4899', borderColor: '#be185d', darkBorderColor: '#f9a8d4' },
  brown: { background: '#92400e', borderColor: '#78350f', darkBorderColor: '#d6a677' },
  navy: { background: '#1e3a8a', borderColor: '#1e40af', darkBorderColor: '#93c5fd' },
  olive: { background: '#4d7c0f', borderColor: '#3f6212', darkBorderColor: '#bef264' },
  maroon: { background: '#7f1d1d', borderColor: '#991b1b', darkBorderColor: '#fca5a5' },
  black: { background: '#0f172a', borderColor: '#020617', darkBorderColor: '#cbd5e1' },
  white: { background: '#ffffff', borderColor: '#94a3b8', darkBorderColor: '#ffffff' },
  gray: { background: '#6b7280', borderColor: '#4b5563', darkBorderColor: '#d1d5db' },
  beige: { background: '#d6c7a1', borderColor: '#b4a178', darkBorderColor: '#f5e7c2' },
  silver: { background: '#cbd5e1', borderColor: '#94a3b8', darkBorderColor: '#e2e8f0' },
  gold: { background: '#eab308', borderColor: '#a16207', darkBorderColor: '#fcd34d' },
  'rose gold': { background: '#b76e79', borderColor: '#9f5560', darkBorderColor: '#fbcfe8' },
  transparent: { background: 'transparent', borderColor: '#475569', darkBorderColor: '#cbd5e1' },
  'black and white': {
    background: 'linear-gradient(90deg, #0f172a 0 50%, #ffffff 50% 100%)',
    borderColor: '#64748b',
    darkBorderColor: '#e2e8f0',
  },
  multicolor: {
    background: 'conic-gradient(#ef4444, #f97316, #eab308, #22c55e, #3b82f6, #a855f7, #ef4444)',
    borderColor: '#64748b',
    darkBorderColor: '#e2e8f0',
  },
};

export const ITEM_COLORS = Object.keys(ITEM_COLOR_SWATCHES) as ItemColor[];

type ItemColorSwatchStyle = React.CSSProperties & {
  '--swatch-border-color': string;
  '--swatch-border-color-dark': string;
};

/** The inline style of a color's swatch. The `.color-swatch` rule picks the border by theme. */
export const getItemColorSwatchStyle = (color: ItemColor): ItemColorSwatchStyle => {
  const swatch = ITEM_COLOR_SWATCHES[color];
  return {
    background: swatch.background,
    '--swatch-border-color': swatch.borderColor,
    '--swatch-border-color-dark': swatch.darkBorderColor,
  };
};

export const toColorTestIdPart = (value: string): string =>
  value
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/(^-|-$)/g, '');
