import React from 'react';
import { DashboardValue, DashboardLabel } from './DashboardText';
import type { Item } from '../../../db';
import { formatUsdAsMoney } from '../../../utils/moneyUtils';
import { useUserStore } from '../../../store';

type ItemTotalPriceCardProps = {
  items: Item[];
};

const ItemTotalPriceCard: React.FC<ItemTotalPriceCardProps> = ({ items }) => {
  const rate = useUserStore((s) => s.moneyConversionRate);
  const total = React.useMemo(
    () => items.reduce((s, item) => s + (item.purchasePrice ?? 0), 0),
    [items],
  );

  if (total === 0) return null;

  const formatted = formatUsdAsMoney(total, rate);

  return (
    <div className="flex h-full w-full flex-col items-center justify-center rounded-2xl border border-border bg-card p-4 shadow-sm">
      <DashboardValue>{formatted}</DashboardValue>
      <DashboardLabel>Total</DashboardLabel>
    </div>
  );
};

export default ItemTotalPriceCard;
