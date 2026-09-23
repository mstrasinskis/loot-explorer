export const HOME_ITEM_VIEW_MODES = [
  { value: 'compact', label: 'Compact' },
  { value: 'standard', label: 'Standard' },
  { value: 'table', label: 'Table' },
] as const;

export type HomeItemViewMode = (typeof HOME_ITEM_VIEW_MODES)[number]['value'];

export const DEFAULT_HOME_ITEM_VIEW_MODE: HomeItemViewMode = 'standard';

export const resolveHomeItemViewMode = (viewMode: unknown): HomeItemViewMode =>
  HOME_ITEM_VIEW_MODES.some(({ value }) => value === viewMode)
    ? (viewMode as HomeItemViewMode)
    : DEFAULT_HOME_ITEM_VIEW_MODE;
