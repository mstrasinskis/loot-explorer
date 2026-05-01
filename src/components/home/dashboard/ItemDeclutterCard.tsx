import React from 'react'
import { useNavigate } from 'react-router-dom'
import type { Item } from '../../../db'
import { calculateDeclutterScores } from '../../../utils/itemDeclutter'
import ItemAvatar from '../../item/ItemAvatar'
import { DashboardLabel } from './DashboardText'

const TOP_N = 9

type ItemDeclutterCardProps = {
  items: Item[]
  photoByItemId: ReadonlyMap<string, string>
}

// TODO: When sameness between shown items is hight, connect them with arrows (bi-directional).

const ItemDeclutterCard: React.FC<ItemDeclutterCardProps> = ({ items, photoByItemId }) => {
  const navigate = useNavigate()

  const candidates = React.useMemo(
    () => calculateDeclutterScores(items).slice(0, TOP_N),
    [items]
  )

  if (candidates.length === 0) return null

  return (
    <div className="w-[220px] rounded-2xl border border-border bg-card p-4 shadow-sm">
      <DashboardLabel className="mt-0 mb-6 block text-center">Declutter Candidates</DashboardLabel>
      <div className="flex flex-wrap gap-4 justify-between">
        {candidates.map(({ item }) => (
          <button
            key={item.id}
            title={item.name}
            className="cursor-pointer rounded-full focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            onClick={() => navigate(`/item/${item.id}`)}
          >
            <ItemAvatar item={item} photo={photoByItemId.get(item.id)} size="lg" />
          </button>
        ))}
      </div>
    </div>
  )
}

export default ItemDeclutterCard
