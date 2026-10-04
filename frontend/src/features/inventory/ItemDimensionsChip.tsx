import type React from 'react';
import { RulerDimensionLine } from 'lucide-react';
import { Badge } from '../../components/ui/badge';
import { formatDimensions, hasDimensions, type ItemDimensions } from '../../item/itemDimensions';

type ChipSize = 'default' | 'lg' | 'xl';

const sizeClass: Record<ChipSize, string> = {
  default: 'max-w-full gap-1 px-2 py-1 text-[10px] font-semibold',
  lg: 'h-auto max-w-full gap-1.5 px-2.5 py-1.5 text-xs font-semibold [&>svg]:size-3.5!',
  xl: 'h-auto max-w-full gap-2 px-3 py-2 text-sm font-semibold [&>svg]:size-4!',
};

type ItemDimensionsChipProps = {
  dimensions: ItemDimensions;
  size?: ChipSize;
  testId?: string;
};

const ItemDimensionsChip: React.FC<ItemDimensionsChipProps> = ({
  dimensions,
  size = 'default',
  testId,
}) => {
  const label = hasDimensions(dimensions) ? `${formatDimensions(dimensions)} cm` : '—';

  return (
    <Badge variant="outline" data-test-id={testId} className={sizeClass[size]}>
      <RulerDimensionLine className="shrink-0" aria-hidden="true" />
      {label}
    </Badge>
  );
};

export default ItemDimensionsChip;
