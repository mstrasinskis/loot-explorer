import React from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft, ArrowRight } from 'lucide-react';
import type { Item } from '../../../db';
import ItemAvatar from '../../inventory/ItemAvatar';
import { DashboardLabel } from './DashboardText';
import { routes } from '../../../routes';

type ItemAgeSpanCardProps = {
  items: Item[];
  photoByItemId?: ReadonlyMap<string, string>;
};

const DATE_FMT = new Intl.DateTimeFormat('en-US', { month: 'short', year: 'numeric' });

function formatSpan(msOldest: number, msNewest: number): string {
  const totalMonths = Math.round((msNewest - msOldest) / (1000 * 60 * 60 * 24 * 30.4375));
  const years = Math.floor(totalMonths / 12);
  const months = totalMonths % 12;
  if (years === 0) return `${months}m`;
  if (months === 0) return `${years}y`;
  return `${years}y ${months}m`;
}

const ItemAgeSpanCard: React.FC<ItemAgeSpanCardProps> = ({ items, photoByItemId }) => {
  const navigate = useNavigate();

  const { oldest, newest } = React.useMemo(() => {
    const dated = items.filter((i) => i.purchaseDate > 0);
    if (dated.length < 2) return { oldest: null, newest: null };
    const sorted = [...dated].sort((a, b) => a.purchaseDate - b.purchaseDate);
    return { oldest: sorted[0], newest: sorted[sorted.length - 1] };
  }, [items]);

  if (!oldest || !newest || oldest.id === newest.id) return null;

  const oldestDate = DATE_FMT.format(new Date(oldest.purchaseDate));
  const newestDate = DATE_FMT.format(new Date(newest.purchaseDate));
  const span = formatSpan(oldest.purchaseDate, newest.purchaseDate);

  return (
    <div
      className="flex flex-col justify-center gap-2 rounded-2xl border border-border bg-card px-5 py-4 shadow-sm select-none"
      style={{ minWidth: 300 }}
    >
      <DashboardLabel className="mt-0">Collection span</DashboardLabel>

      {/* Avatars on the same row as the line so the line is vertically centered on them */}
      <div className="flex items-center gap-3">
        <button
          type="button"
          className="cursor-pointer shrink-0 rounded-full transition-opacity hover:opacity-80"
          onClick={() => navigate(routes.inventoryItem(oldest.id))}
        >
          <ItemAvatar item={oldest} photo={photoByItemId?.get(oldest.id)} size="lg" />
        </button>

        {/* Line split by the label: ←—— span ——→ */}
        <div className="flex flex-1 items-center gap-1.5 text-muted-foreground">
          <ArrowLeft className="size-3 shrink-0" />
          <div className="h-px flex-1 bg-border" />
          <span className="whitespace-nowrap text-[11px] font-medium">{span}</span>
          <div className="h-px flex-1 bg-border" />
          <ArrowRight className="size-3 shrink-0" />
        </div>

        <button
          type="button"
          className="cursor-pointer shrink-0 rounded-full transition-opacity hover:opacity-80"
          onClick={() => navigate(routes.inventoryItem(newest.id))}
        >
          <ItemAvatar item={newest} photo={photoByItemId?.get(newest.id)} size="lg" />
        </button>
      </div>

      {/* Dates below each avatar */}
      <div className="flex justify-between text-[11px] text-muted-foreground">
        <span>{oldestDate}</span>
        <span>{newestDate}</span>
      </div>
    </div>
  );
};

export default ItemAgeSpanCard;
