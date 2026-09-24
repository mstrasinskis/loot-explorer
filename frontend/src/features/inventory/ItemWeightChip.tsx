import type React from 'react';
import { WeightTilde } from 'lucide-react';
import { Badge } from '../../components/ui/badge';

type ChipSize = 'default' | 'lg' | 'xl';

const sizeClass: Record<ChipSize, string> = {
  default: 'max-w-full gap-1 px-2 py-1 text-[10px] font-semibold',
  lg: 'h-auto max-w-full gap-1.5 px-2.5 py-1.5 text-xs font-semibold [&>svg]:size-3.5!',
  xl: 'h-auto max-w-full gap-2 px-3 py-2 text-sm font-semibold [&>svg]:size-4!',
};

type ItemWeightChipProps = {
  weight?: number;
  size?: ChipSize;
  testId?: string;
};

const ItemWeightChip: React.FC<ItemWeightChipProps> = ({ weight, size = 'default', testId }) => (
  <Badge variant="outline" data-test-id={testId} className={sizeClass[size]}>
    <WeightTilde className="shrink-0" aria-hidden="true" />
    {weight != null && weight > 0 ? `${weight} kg` : 'N/A'}
  </Badge>
);

export default ItemWeightChip;
