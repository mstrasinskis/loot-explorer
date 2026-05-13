import React from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import type { Item } from '../../../db';
import { calculateDeclutterScores } from '../../../utils/itemDeclutter';
import ItemAvatar from '../../inventory/ItemAvatar';
import { DashboardLabel } from './DashboardText';
import { routes } from '../../../routes';

const TOP_N = 9;
const NAME_MAX = 18;

const NAV_BUTTON_CLASS =
  'rounded-lg p-1.5 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground';

type ItemDeclutterCardProps = {
  items: Item[];
  photoByItemId: ReadonlyMap<string, string>;
};

const ItemDeclutterCard: React.FC<ItemDeclutterCardProps> = ({ items, photoByItemId }) => {
  const navigate = useNavigate();
  const [index, setIndex] = React.useState(0);

  const candidates = React.useMemo(() => calculateDeclutterScores(items).slice(0, TOP_N), [items]);

  if (candidates.length === 0) return null;

  const safeIndex = Math.min(index, candidates.length - 1);
  const { item } = candidates[safeIndex];
  const truncatedName =
    item.name.length > NAME_MAX ? `${item.name.slice(0, NAME_MAX)}…` : item.name;

  const prev = () => setIndex((i) => (i - 1 + candidates.length) % candidates.length);
  const next = () => setIndex((i) => (i + 1) % candidates.length);

  return (
    <div className="flex h-full w-full flex-col rounded-2xl border border-border bg-card shadow-sm">
      {/* Header with nav */}
      <div className="flex items-center justify-between px-2 pt-3 pb-1">
        <button type="button" onClick={prev} className={NAV_BUTTON_CLASS}>
          <ChevronLeft className="size-4" />
        </button>
        <DashboardLabel className="mt-0">
          Declutter {safeIndex + 1} / {candidates.length}
        </DashboardLabel>
        <button type="button" onClick={next} className={NAV_BUTTON_CLASS}>
          <ChevronRight className="size-4" />
        </button>
      </div>

      {/* Item centered */}
      <div className="flex flex-1 items-center justify-center gap-3 px-4 py-5">
        <button
          type="button"
          className="cursor-pointer shrink-0 rounded-full transition-opacity hover:opacity-80"
          onClick={() => navigate(routes.inventoryItem(item.id))}
        >
          <ItemAvatar item={item} photo={photoByItemId.get(item.id)} size="lg" />
        </button>
        <span className="text-sm font-medium text-foreground">{truncatedName}</span>
      </div>
    </div>
  );
};

export default ItemDeclutterCard;
