import React from 'react';
import { useNavigate } from 'react-router-dom';
import type { Item } from '../../../db';
import { createCostPerUseById } from '../itemList/homeItemListUtils';
import { formatUsdAsMoney } from '../../../utils/moneyUtils';
import ItemAvatar from '../../inventory/ItemAvatar';
import { DashboardLabel } from './DashboardText';
import { routes } from '../../../routes';
import { useUserStore } from '../../../store';

const TOP_N = 3;

type ItemHighestCostPerUseCardProps = {
  items: Item[];
  photoByItemId: ReadonlyMap<string, string>;
};

const ItemHighestCostPerUseCard: React.FC<ItemHighestCostPerUseCardProps> = ({
  items,
  photoByItemId,
}) => {
  const navigate = useNavigate();
  const rate = useUserStore((s) => s.moneyConversionRate);

  const top = React.useMemo(() => {
    const costPerUseById = createCostPerUseById(items);
    return items
      .map((item) => ({ item, costPerUse: costPerUseById.get(item.id) ?? 0 }))
      .filter((e) => e.costPerUse > 0)
      .sort((a, b) => b.costPerUse - a.costPerUse)
      .slice(0, TOP_N);
  }, [items]);

  if (top.length === 0) return null;

  return (
    <div className="flex h-full w-full flex-col rounded-2xl border border-border bg-card p-4 shadow-sm">
      <DashboardLabel className="mt-0 mb-3 block text-center">Highest Cost / Use</DashboardLabel>
      <div className="flex flex-1 flex-col justify-center gap-2">
        {top.map(({ item, costPerUse }) => (
          <button
            type="button"
            key={item.id}
            className="flex items-center gap-3 rounded-xl p-1.5 text-left transition-colors hover:bg-accent"
            onClick={() => navigate(routes.inventoryItem(item.id))}
          >
            <ItemAvatar item={item} photo={photoByItemId.get(item.id)} />
            <div className="flex min-w-0 flex-1 flex-col">
              <span className="truncate text-sm font-medium text-foreground">{item.name}</span>
              <span className="text-xs text-muted-foreground">{formatUsdAsMoney(costPerUse, rate)} / use</span>
            </div>
          </button>
        ))}
      </div>
    </div>
  );
};

export default ItemHighestCostPerUseCard;
