import React from 'react';
import type { Item } from '../../../db';
import { createCostPerUseById } from '../itemList/homeItemListUtils';
import { DashboardValue, DashboardLabel } from './DashboardText';
import { formatUsdAsMoney } from '../../../utils/moneyUtils';
import { useUserStore } from '../../../store';

type ItemCostPerUseCardProps = {
  items: Item[];
};

const ItemCostPerUseCard: React.FC<ItemCostPerUseCardProps> = ({ items }) => {
  const rate = useUserStore((s) => s.moneyConversionRate);
  const avgCostPerUse = React.useMemo(() => {
    if (items.length === 0) return 0;
    const costPerUseById = createCostPerUseById(items);
    const values = Array.from(costPerUseById.values()).filter((v) => v > 0);
    if (values.length === 0) return 0;
    return values.reduce((s, v) => s + v, 0) / values.length;
  }, [items]);

  return (
    <div className="flex h-full w-full flex-col items-center justify-center rounded-2xl border border-border bg-card p-4 shadow-sm">
      <DashboardValue>{formatUsdAsMoney(avgCostPerUse, rate)}</DashboardValue>
      <DashboardLabel>avg cost / use</DashboardLabel>
    </div>
  );
};

export default ItemCostPerUseCard;
