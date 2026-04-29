import React from 'react'

type ItemTagChipProps = {
  tag: string
}

const ItemTagChip: React.FC<ItemTagChipProps> = ({ tag }) => (
  <span className="theme-chip rounded-md px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wider">
    {tag}
  </span>
)

export default ItemTagChip
