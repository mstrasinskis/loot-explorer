import type React from 'react'
import { Badge } from '../ui/badge'
import ItemMaterialIcon from './ItemMaterialIcon'

type ItemMaterialChipProps = {
  material: string
  testId?: string
}

const ItemMaterialChip: React.FC<ItemMaterialChipProps> = ({ material, testId }) => (
  <Badge variant="outline" data-test-id={testId} className="max-w-full gap-1 px-2 py-1 text-[10px] font-semibold">
    <ItemMaterialIcon material={material} className="size-3 shrink-0" aria-hidden="true" />
    {material || 'N/A'}
  </Badge>
)

export default ItemMaterialChip
