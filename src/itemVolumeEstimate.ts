export interface ItemVolumeEstimate {
  dimensionsCm: {
    width: number;
    height: number;
    depth: number;
  };
  compressibility: 'high' | 'medium' | 'none';
  confidence: number;
}

export type VolumeCompressibility = ItemVolumeEstimate['compressibility'];

export const VOLUME_COMPRESSIBILITY_OPTIONS: ReadonlyArray<{
  value: VolumeCompressibility;
  label: string;
}> = [
  { value: 'none', label: 'Rigid (not compressible)' },
  { value: 'medium', label: 'Soft (medium compression)' },
  { value: 'high', label: 'Highly compressible (clothing, bedding)' },
];

const fmtDim = (n: number) => (Number.isInteger(n) ? String(n) : n.toFixed(1));

export const hasVolumeDimensions = (ve: ItemVolumeEstimate): boolean => {
  const { width, height, depth } = ve.dimensionsCm;
  return width > 0 && height > 0 && depth > 0;
};

export const formatVolumeDimensions = (ve: ItemVolumeEstimate): string => {
  const { width, height, depth } = ve.dimensionsCm;
  return `${fmtDim(width)}×${fmtDim(height)}×${fmtDim(depth)}`;
};

export const DEFAULT_VOLUME_ESTIMATE: ItemVolumeEstimate = {
  dimensionsCm: { width: 0, height: 0, depth: 0 },
  compressibility: 'none',
  confidence: 0,
};

export const normalizeItemVolumeEstimate = (value: unknown): ItemVolumeEstimate => {
  if (typeof value !== 'object' || value === null) return DEFAULT_VOLUME_ESTIMATE;
  const v = value as Record<string, unknown>;

  const dim = v.dimensionsCm;
  if (typeof dim !== 'object' || dim === null) return DEFAULT_VOLUME_ESTIMATE;
  const d = dim as Record<string, unknown>;
  const width = typeof d.width === 'number' && d.width >= 0 ? d.width : undefined;
  const height = typeof d.height === 'number' && d.height >= 0 ? d.height : undefined;
  const depth = typeof d.depth === 'number' && d.depth >= 0 ? d.depth : undefined;
  if (width === undefined || height === undefined || depth === undefined)
    return DEFAULT_VOLUME_ESTIMATE;

  const compressibilityValues: VolumeCompressibility[] = ['high', 'medium', 'none'];
  if (!compressibilityValues.includes(v.compressibility as VolumeCompressibility))
    return DEFAULT_VOLUME_ESTIMATE;

  const confidence =
    typeof v.confidence === 'number' && v.confidence >= 0 && v.confidence <= 1 ? v.confidence : 0.5;

  return {
    dimensionsCm: { width, height, depth },
    compressibility: v.compressibility as VolumeCompressibility,
    confidence,
  };
};
