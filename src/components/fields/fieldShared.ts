export const DEFAULT_LABEL_CLASSNAME = 'block text-sm font-medium text-slate-700 dark:text-slate-300'
export const DEFAULT_DESCRIPTION_CLASSNAME = 'mt-1 text-xs text-slate-500 dark:text-slate-400'
export const DEFAULT_ERROR_CLASSNAME = 'mt-1 text-xs font-semibold text-red-600 dark:text-red-300'

export const getDescribedBy = (descriptionId?: string, errorId?: string): string | undefined => (
  [descriptionId, errorId].filter(Boolean).join(' ') || undefined
)
