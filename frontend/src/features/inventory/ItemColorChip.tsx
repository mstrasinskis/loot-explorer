import type React from 'react';
import { getItemColorSwatchStyle, type ItemColor } from '../../item/itemColor';
import ItemChip, { type ChipSize } from './ItemChip';

type ItemColorChipProps = {
  color: ItemColor;
  size?: ChipSize;
  testId?: string;
};

const ItemColorChip: React.FC<ItemColorChipProps> = ({ color, size, testId }) => (
  <ItemChip
    variant="outline"
    size={size}
    icon={<span className="block rounded-full border" style={getItemColorSwatchStyle(color)} />}
    testId={testId}
  >
    <span className="capitalize">{color}</span>
  </ItemChip>
);

export default ItemColorChip;
