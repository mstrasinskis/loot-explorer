import type React from 'react';
import { WeightTilde } from 'lucide-react';
import ItemChip, { type ChipSize } from './ItemChip';

type ItemWeightChipProps = {
  weight: number;
  size?: ChipSize;
  testId?: string;
};

const ItemWeightChip: React.FC<ItemWeightChipProps> = ({ weight, size, testId }) => (
  <ItemChip variant="outline" size={size} icon={<WeightTilde />} testId={testId}>
    {weight > 0 ? `${weight} kg` : 'N/A'}
  </ItemChip>
);

export default ItemWeightChip;
