import React from 'react'
import { Badge } from '../ui/badge'

type ItemTagChipProps = {
  tag: string
}

const ItemTagChip: React.FC<ItemTagChipProps> = ({ tag }) => (
  <Badge variant="secondary" className="theme-chip rounded-md px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wider">
    {tag}
  </Badge>
)

export default ItemTagChip
