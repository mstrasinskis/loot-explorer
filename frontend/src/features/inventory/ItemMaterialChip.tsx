import type React from 'react';
import { Badge } from '../../components/ui/badge';
import type { ItemMaterial } from '../../item/itemMaterial';
import ItemMaterialIcon from './ItemMaterialIcon';

type ChipSize = 'default' | 'lg' | 'xl';

const sizeClass: Record<ChipSize, string> = {
  default: 'max-w-full gap-1 px-2 py-1 text-[10px] font-semibold',
  lg: 'h-auto max-w-full gap-1.5 px-2.5 py-1.5 text-xs font-semibold [&>svg]:size-3.5!',
  xl: 'h-auto max-w-full gap-2 px-3 py-2 text-sm font-semibold [&>svg]:size-4!',
};

type ItemMaterialChipProps = {
  material: ItemMaterial;
  size?: ChipSize;
  testId?: string;
};

const ItemMaterialChip: React.FC<ItemMaterialChipProps> = ({
  material,
  size = 'default',
  testId,
}) => (
  <Badge variant="outline" data-test-id={testId} className={sizeClass[size]}>
    <ItemMaterialIcon material={material} className="shrink-0" aria-hidden="true" />
    {material}
  </Badge>
);

export default ItemMaterialChip;
