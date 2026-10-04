/** An item's width, height and depth in centimeters. Zero in every one means unknown. */
export interface ItemDimensions {
  width: number;
  height: number;
  depth: number;
}

export const UNKNOWN_DIMENSIONS: ItemDimensions = { width: 0, height: 0, depth: 0 };

const fmtDim = (n: number) => (Number.isInteger(n) ? String(n) : n.toFixed(1));

export const hasDimensions = ({ width, height, depth }: ItemDimensions): boolean =>
  width > 0 && height > 0 && depth > 0;

export const formatDimensions = ({ width, height, depth }: ItemDimensions): string =>
  `${fmtDim(width)}×${fmtDim(height)}×${fmtDim(depth)}`;
