import React from 'react'
import type { Item } from '../../../db'
import { findSimilarItemGroups } from '../../../utils/itemSameness'
import ItemAvatar from '../../item/ItemAvatar'
import { AvatarGroup, AvatarGroupCount } from '../../ui/avatar'
import { DashboardLabel } from './DashboardText'

const SIMILARITY_THRESHOLD = 0.7
const MAX_ITEMS_PER_GROUP = 25
const MAX_VISIBLE_PER_GROUP = 5
const MAX_GROUPS = 15
const MAX_ITEMS = 30

type ItemSimilarityCardProps = {
  items: Item[]
  photoByItemId: ReadonlyMap<string, string>
}

const ItemSimilarityCard: React.FC<ItemSimilarityCardProps> = ({ items, photoByItemId }) => {
  const groups = React.useMemo(
    () => findSimilarItemGroups(items, SIMILARITY_THRESHOLD, MAX_GROUPS, MAX_ITEMS_PER_GROUP, MAX_ITEMS),
    [items],
  )

  if (groups.length === 0) return null

  return (
    <div className="rounded-2xl border border-border bg-card p-4 shadow-sm">
      <DashboardLabel className="mt-0 mb-3 block">Similar groups</DashboardLabel>
      <div className="flex flex-wrap gap-4">
        {groups.map((group, i) => {
          const visible = group.slice(0, MAX_VISIBLE_PER_GROUP)
          const overflow = group.length - visible.length
          return (
            <AvatarGroup key={i}>
              {visible.map((item) => (
                <ItemAvatar
                  key={item.id}
                  item={item}
                  photo={photoByItemId.get(item.id)}
                  size="lg"
                />
              ))}
              {overflow > 0 && <AvatarGroupCount>+{overflow}</AvatarGroupCount>}
            </AvatarGroup>
          )
        })}
      </div>
    </div>
  )
}

export default ItemSimilarityCard
