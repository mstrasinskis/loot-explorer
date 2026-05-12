import type React from 'react';
import { RulerDimensionLine } from 'lucide-react';
import { Badge } from '../ui/badge';
import { hasVolumeDimensions, type ItemVolumeEstimate } from '../../itemVolumeEstimate';

type ChipSize = 'default' | 'lg' | 'xl';

const sizeClass: Record<ChipSize, string> = {
  default: 'max-w-full gap-1 px-2 py-1 text-[10px] font-semibold',
  lg: 'h-auto max-w-full gap-1.5 px-2.5 py-1.5 text-xs font-semibold [&>svg]:size-3.5!',
  xl: 'h-auto max-w-full gap-2 px-3 py-2 text-sm font-semibold [&>svg]:size-4!',
};

const fmtDim = (n: number) => (Number.isInteger(n) ? String(n) : n.toFixed(1));

type ItemDimensionsChipProps = {
  volumeEstimate: ItemVolumeEstimate;
  size?: ChipSize;
  testId?: string;
};

const ItemDimensionsChip: React.FC<ItemDimensionsChipProps> = ({
  volumeEstimate,
  size = 'default',
  testId,
}) => {
  const label = hasVolumeDimensions(volumeEstimate)
    ? `${fmtDim(volumeEstimate.dimensionsCm.width)}×${fmtDim(volumeEstimate.dimensionsCm.height)}×${fmtDim(volumeEstimate.dimensionsCm.depth)} cm`
    : '—';

  return (
    <Badge variant="outline" data-test-id={testId} className={sizeClass[size]}>
      <RulerDimensionLine className="shrink-0" aria-hidden="true" />
      {label}
    </Badge>
  );
};

export default ItemDimensionsChip;
