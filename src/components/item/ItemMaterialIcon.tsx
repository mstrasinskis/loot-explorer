import type React from 'react'
import {
  Amphora,
  Balloon,
  CirclePile,
  FlaskConical,
  InspectionPanel,
  MirrorRectangular,
  Shapes,
  Spool,
  StickyNote,
  Trees,
  Vegan,
  type LucideProps,
} from 'lucide-react'

const MATERIAL_ICON_MAP: Record<string, React.FC<LucideProps>> = {
  canvas: Spool,
  ceramic: Amphora,
  cotton: Spool,
  denim: Spool,
  glass: MirrorRectangular,
  leather: Vegan,
  metal: InspectionPanel,
  mixed: Shapes,
  paper: StickyNote,
  plastic: CirclePile,
  rubber: Balloon,
  synthetic: FlaskConical,
  wood: Trees,
  wool: Spool,
}

type ItemMaterialIconProps = LucideProps & {
  material: string
}

const ItemMaterialIcon: React.FC<ItemMaterialIconProps> = ({ material, ...props }) => {
  const Icon = MATERIAL_ICON_MAP[material.toLowerCase()] ?? Shapes
  return <Icon {...props} />
}

export default ItemMaterialIcon
