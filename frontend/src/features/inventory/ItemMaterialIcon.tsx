import type React from 'react';
import {
  Amphora,
  Balloon,
  CirclePile,
  Hexagon,
  InspectionPanel,
  type LucideIcon,
  type LucideProps,
  MirrorRectangular,
  Shapes,
  Spool,
  StickyNote,
  Trees,
  Vegan,
} from 'lucide-react';
import type { ItemMaterial } from '../../item/itemMaterial';

export const MATERIAL_ICONS: Record<ItemMaterial, LucideIcon> = {
  plastic: CirclePile,
  metal: InspectionPanel,
  glass: MirrorRectangular,
  wood: Trees,
  ceramic: Amphora,
  paper: StickyNote,
  rubber: Balloon,
  leather: Vegan,
  cotton: Spool,
  wool: Spool,
  canvas: Spool,
  synthetic: Hexagon,
  mixed: Shapes,
};

type ItemMaterialIconProps = LucideProps & {
  material: ItemMaterial;
};

const ItemMaterialIcon: React.FC<ItemMaterialIconProps> = ({ material, ...props }) => {
  const Icon = MATERIAL_ICONS[material];
  return <Icon {...props} />;
};

export default ItemMaterialIcon;
