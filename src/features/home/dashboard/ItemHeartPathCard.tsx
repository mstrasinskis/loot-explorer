import React from 'react';
import {
  Heart,
  Sparkles,
  Smile,
  Star,
  Weight,
  BadgeQuestionMark,
  Ban,
  Frown,
  Box,
  Balloon,
  DollarSign,
  Ghost,
  Bone,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import type { Item } from '../../../db';
import ItemAvatar from '../../inventory/ItemAvatar';
import { Slider } from '../../../components/ui/slider';

const AREA_W = 400;
const AREA_H = 346;
const ICON_SIZE = 266; // ≈ 2/3 of AREA_H + 15%
const OFFSET_X = Math.round((AREA_W - ICON_SIZE) / 2); // 67
const OFFSET_Y = Math.round((AREA_H - ICON_SIZE) / 2); // 40
const SCALE = ICON_SIZE / 24;
const AVATAR_HALF = 12; // sm avatar = size-6 = 24px

const GEO_SELECTOR = 'path, circle, ellipse, line, polygon, polyline, rect';

const ICONS: { label: string; icon: LucideIcon }[] = [
  { label: 'Heart', icon: Heart },
  { label: 'Sparkles', icon: Sparkles },
  { label: 'Smile', icon: Smile },
  { label: 'Star', icon: Star },
  { label: 'Weight', icon: Weight },
  { label: 'Badge ?', icon: BadgeQuestionMark },
  { label: 'Ban', icon: Ban },
  { label: 'Frown', icon: Frown },
  { label: 'Box', icon: Box },
  { label: 'Balloon', icon: Balloon },
  { label: 'Dollar', icon: DollarSign },
  { label: 'Ghost', icon: Ghost },
  { label: 'Bone', icon: Bone },
];

type ItemHeartPathCardProps = {
  items: Item[];
  photoByItemId?: ReadonlyMap<string, string>;
};

const ItemHeartPathCard: React.FC<ItemHeartPathCardProps> = ({ items, photoByItemId }) => {
  const iconContainerRef = React.useRef<HTMLDivElement>(null);
  const [iconIndex, setIconIndex] = React.useState(0);
  const [count, setCount] = React.useState(15);
  const [points, setPoints] = React.useState<{ x: number; y: number }[]>([]);
  const [animKey, setAnimKey] = React.useState(0);

  const shuffledItems = React.useMemo(() => [...items].sort(() => Math.random() - 0.5), [items]);

  const computePoints = React.useCallback((n: number) => {
    const container = iconContainerRef.current;
    if (!container) return;
    const elements = Array.from(container.querySelectorAll<SVGGeometryElement>(GEO_SELECTOR));
    if (elements.length === 0) return;
    const lengths = elements.map((el) => el.getTotalLength());
    const total = lengths.reduce((a, b) => a + b, 0);
    if (total === 0) return;
    setPoints(
      Array.from({ length: n }, (_, i) => {
        let dist = (i / n) * total;
        for (let j = 0; j < elements.length; j++) {
          if (dist <= lengths[j]) {
            const pt = elements[j].getPointAtLength(dist);
            return {
              x: OFFSET_X + pt.x * SCALE - AVATAR_HALF,
              y: OFFSET_Y + pt.y * SCALE - AVATAR_HALF,
            };
          }
          dist -= lengths[j];
        }
        const last = elements[elements.length - 1];
        const pt = last.getPointAtLength(lengths[lengths.length - 1]);
        return {
          x: OFFSET_X + pt.x * SCALE - AVATAR_HALF,
          y: OFFSET_Y + pt.y * SCALE - AVATAR_HALF,
        };
      }),
    );
  }, []);

  // Icon change: recompute + reset animation
  React.useEffect(() => {
    computePoints(count);
    setAnimKey((k) => k + 1);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [computePoints, count]);

  // Count change: recompute only
  React.useEffect(() => {
    computePoints(count);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [count, computePoints]);

  const { label, icon: CurrentIcon } = ICONS[iconIndex];
  const prev = () => setIconIndex((i) => (i - 1 + ICONS.length) % ICONS.length);
  const next = () => setIconIndex((i) => (i + 1) % ICONS.length);

  return (
    <div className="flex w-[400px] flex-col overflow-hidden rounded-2xl border border-border bg-card shadow-sm select-none">
      <style>{`
        @keyframes path-avatar-appear {
          from { opacity: 0; transform: scale(0.5); }
          to   { opacity: 1; transform: scale(1); }
        }
      `}</style>

      {/* Icon nav */}
      <div className="flex items-center justify-between px-2 pb-1 pt-3">
        <button
          type="button"
          onClick={prev}
          className="rounded-lg p-1.5 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
        >
          <ChevronLeft className="size-4" />
        </button>
        <span className="text-xs font-medium text-muted-foreground">{label}</span>
        <button
          type="button"
          onClick={next}
          className="rounded-lg p-1.5 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
        >
          <ChevronRight className="size-4" />
        </button>
      </div>

      {/* Avatar area */}
      <div className="relative shrink-0" style={{ width: AREA_W, height: AREA_H }}>
        {/* Hidden icon rendered at true size so getPointAtLength returns 0-24 user units */}
        <div
          ref={iconContainerRef}
          aria-hidden
          className="pointer-events-none absolute opacity-0"
          style={{ left: OFFSET_X, top: OFFSET_Y, width: ICON_SIZE, height: ICON_SIZE }}
        >
          <CurrentIcon size={ICON_SIZE} />
        </div>

        {/* Avatars — key resets animation on icon change */}
        <div key={animKey}>
          {points.map((pt, i) => {
            const item = shuffledItems[i];
            if (!item) return null;
            return (
              <div
                key={item.id}
                className="absolute"
                style={{
                  left: pt.x,
                  top: pt.y,
                  opacity: 0,
                  animation: 'path-avatar-appear 0.35s ease forwards',
                  animationDelay: `${i * 60}ms`,
                }}
              >
                <ItemAvatar item={item} photo={photoByItemId?.get(item.id)} size="sm" />
              </div>
            );
          })}
        </div>
      </div>

      {/* Count slider */}
      <div className="px-4 pb-4 pt-2">
        <Slider min={5} max={35} step={1} value={[count]} onValueChange={([v]) => setCount(v)} />
        <div className="mt-1.5 flex justify-between text-[10px] text-muted-foreground">
          <span>5</span>
          <span>{count} items</span>
          <span>35</span>
        </div>
      </div>
    </div>
  );
};

export default ItemHeartPathCard;
