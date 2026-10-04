import type React from 'react';
import type { ItemMaterial } from '../../item/itemMaterial';
import ItemChip, { type ChipSize } from './ItemChip';
import ItemMaterialIcon from './ItemMaterialIcon';

type ItemMaterialChipProps = {
  material: ItemMaterial;
  size?: ChipSize;
  testId?: string;
};

const ItemMaterialChip: React.FC<ItemMaterialChipProps> = ({ material, size, testId }) => (
  <ItemChip
    variant="outline"
    size={size}
    icon={<ItemMaterialIcon material={material} />}
    testId={testId}
  >
    {material}
  </ItemChip>
);

export default ItemMaterialChip;
