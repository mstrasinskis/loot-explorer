import type React from 'react';
import { DashboardValue, DashboardLabel } from './DashboardText';

type ItemCountCardProps = {
  visibleCount: number;
  totalCount: number;
};

const ItemCountCard: React.FC<ItemCountCardProps> = ({ visibleCount, totalCount }) => {
  return (
    <div className="flex h-full w-full flex-col items-center justify-center rounded-2xl border border-border bg-card p-4 shadow-sm">
      <DashboardValue>{visibleCount}</DashboardValue>
      <DashboardLabel>of {totalCount} items</DashboardLabel>
    </div>
  );
};

export default ItemCountCard;
