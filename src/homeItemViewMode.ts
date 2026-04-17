export const HOME_ITEM_VIEW_MODES = [
  { value: 'compact', label: 'Compact' },
  { value: 'standard', label: 'Standard' },
  { value: 'auto', label: 'Auto' },
] as const

export type HomeItemViewMode = typeof HOME_ITEM_VIEW_MODES[number]['value']

export const DEFAULT_HOME_ITEM_VIEW_MODE: HomeItemViewMode = 'standard'

export const resolveHomeItemViewMode = (
  viewMode: HomeItemViewMode,
  isCompactViewport: boolean
): Exclude<HomeItemViewMode, 'auto'> => {
  if (viewMode === 'auto') {
    return isCompactViewport ? 'compact' : 'standard'
  }

  return viewMode
}
