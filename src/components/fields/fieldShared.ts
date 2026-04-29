export const getDescribedBy = (descriptionId?: string, errorId?: string): string | undefined => (
  [descriptionId, errorId].filter(Boolean).join(' ') || undefined
)
