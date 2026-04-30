import type React from 'react'
import { RulerDimensionLine } from 'lucide-react'
import { Badge } from '../ui/badge'
import { getItemSizeDisplayName } from '../../itemSize'
import type { ItemSize } from '../../itemSize'

type ItemSizeChipProps = {
  size?: ItemSize | string
  testId?: string
}

const ItemSizeChip: React.FC<ItemSizeChipProps> = ({ size, testId }) => (
  <Badge variant="outline" data-test-id={testId} className="max-w-full gap-1 px-2 py-1 text-[10px] font-semibold">
    <RulerDimensionLine className="size-3 shrink-0" aria-hidden="true" />
    {size ? getItemSizeDisplayName(size) : 'N/A'}
  </Badge>
)

export default ItemSizeChip
