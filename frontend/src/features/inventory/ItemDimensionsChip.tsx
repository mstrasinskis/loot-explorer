import type React from 'react';
import { RulerDimensionLine } from 'lucide-react';
import { formatDimensions, hasDimensions, type ItemDimensions } from '../../item/itemDimensions';
import ItemChip, { type ChipSize } from './ItemChip';

type ItemDimensionsChipProps = {
  dimensions: ItemDimensions;
  size?: ChipSize;
  testId?: string;
};

const ItemDimensionsChip: React.FC<ItemDimensionsChipProps> = ({ dimensions, size, testId }) => (
  <ItemChip variant="outline" size={size} icon={<RulerDimensionLine />} testId={testId}>
    {hasDimensions(dimensions) ? `${formatDimensions(dimensions)} cm` : '—'}
  </ItemChip>
);

export default ItemDimensionsChip;
