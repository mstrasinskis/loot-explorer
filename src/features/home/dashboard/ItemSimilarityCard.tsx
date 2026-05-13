import React from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import type { Item } from '../../../db';
import { findSimilarItemGroups } from '../../../utils/itemSameness';
import ItemAvatar from '../../inventory/ItemAvatar';
import { AvatarGroup, AvatarGroupCount } from '../../../components/ui/avatar';
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '../../../components/ui/tooltip';
import { DashboardLabel } from './DashboardText';
import { routes } from '../../../routes';

const SIMILARITY_THRESHOLD = 0.7;
const MAX_ITEMS_PER_GROUP = 25;
const MAX_GROUPS = 15;
const MAX_ITEMS = 30;
const MAX_VISIBLE = 3; // show up to 3 avatars, rest collapsed into +N

const NAV_BUTTON_CLASS =
  'rounded-lg p-1.5 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground';

type ItemSimilarityCardProps = {
  items: Item[];
  photoByItemId: ReadonlyMap<string, string>;
};

const ItemSimilarityCard: React.FC<ItemSimilarityCardProps> = ({ items, photoByItemId }) => {
  const navigate = useNavigate();
  const [index, setIndex] = React.useState(0);

  const groups = React.useMemo(
    () =>
      findSimilarItemGroups(
        items,
        SIMILARITY_THRESHOLD,
        MAX_GROUPS,
        MAX_ITEMS_PER_GROUP,
        MAX_ITEMS,
      ),
    [items],
  );

  if (groups.length === 0) return null;

  // Clamp index in case groups shrink after a filter change.
  const safeIndex = Math.min(index, groups.length - 1);
  const group = groups[safeIndex];
  const visible = group.slice(0, MAX_VISIBLE);
  const overflow = group.length - visible.length;

  const prev = () => setIndex((i) => (i - 1 + groups.length) % groups.length);
  const next = () => setIndex((i) => (i + 1) % groups.length);

  return (
    <div className="flex h-full w-full flex-col rounded-2xl border border-border bg-card shadow-sm">
      {/* Header with nav */}
      <div className="flex items-center justify-between px-2 pt-3 pb-1">
        <button type="button" onClick={prev} className={NAV_BUTTON_CLASS}>
          <ChevronLeft className="size-4" />
        </button>
        <DashboardLabel className="mt-0">
          Similar Items {safeIndex + 1} / {groups.length}
        </DashboardLabel>
        <button type="button" onClick={next} className={NAV_BUTTON_CLASS}>
          <ChevronRight className="size-4" />
        </button>
      </div>

      {/* Group centered */}
      <div className="flex flex-1 items-center justify-center px-4 py-5">
        <TooltipProvider>
          <AvatarGroup>
            {visible.map((item) => (
              <Tooltip key={item.id}>
                <TooltipTrigger asChild>
                  <button
                    type="button"
                    className="cursor-pointer rounded-full transition-opacity hover:opacity-80"
                    onClick={() => navigate(routes.inventoryItem(item.id))}
                  >
                    <ItemAvatar item={item} photo={photoByItemId.get(item.id)} size="lg" />
                  </button>
                </TooltipTrigger>
                <TooltipContent>{item.name}</TooltipContent>
              </Tooltip>
            ))}
            {overflow > 0 && (
              <Tooltip>
                <TooltipTrigger asChild>
                  <AvatarGroupCount>+{overflow}</AvatarGroupCount>
                </TooltipTrigger>
                <TooltipContent>
                  <div className="flex flex-col gap-0.5">
                    {group.slice(MAX_VISIBLE).map((item) => (
                      <span key={item.id}>{item.name}</span>
                    ))}
                  </div>
                </TooltipContent>
              </Tooltip>
            )}
          </AvatarGroup>
        </TooltipProvider>
      </div>
    </div>
  );
};

export default ItemSimilarityCard;
