import React from 'react'
import { Badge } from '../ui/badge'

type ItemTagChipProps = {
  tag: string
}

const ItemTagChip: React.FC<ItemTagChipProps> = ({ tag }) => (
  <Badge variant="secondary">{tag}</Badge>
)

export default ItemTagChip
