import React from 'react'

type ItemTagChipProps = {
  tag: string
}

const ItemTagChip: React.FC<ItemTagChipProps> = ({ tag }) => (
  <span className="rounded-md bg-slate-100 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wider text-slate-500">
    {tag}
  </span>
)

export default ItemTagChip
