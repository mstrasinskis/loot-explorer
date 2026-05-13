import React from 'react';
import { useNavigate } from 'react-router-dom';
import { DollarSign, Weight, Maximize2, ChevronLeft, ChevronRight } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import type { Item } from '../../../db';
import { formatUsdAsMoney } from '../../../utils/moneyUtils';
import { useUserStore } from '../../../store';
import { isItemSize } from '../../../itemSize';
import type { ItemSize } from '../../../itemSize';
import ItemAvatar from '../../inventory/ItemAvatar';
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '../../../components/ui/tooltip';
import { routes } from '../../../routes';

const AREA_W = 300;
const AREA_H = 290;
const CX = 150;
const CY = 148;

const ORBIT_SLICES = [3, 5] as const;
const MAX_TOTAL_ITEMS = ORBIT_SLICES.reduce((a, b) => a + b, 0);

const ORBIT_RADII = [Math.round(AREA_W / 7), Math.round(AREA_W / 3)];
const ORBIT_PERIODS = ORBIT_RADII.map((r) => +(50 * (r / ORBIT_RADII[0]) ** 1.5).toFixed(1));

const CENTER_DIAMETER = 36;
const CENTER_ICON_SIZE = 16;
const ORBIT_AVATAR_SIZES = ['default', 'sm'] as const;
const ORBIT_AVATAR_HALVES = [16, 12] as const;
const RING_STROKE = 'var(--border)';
const RING_STROKE_WIDTH = 1;
const RING_DASH = '4 6';

const APPEAR_DURATION_S = 0.35;
const APPEAR_STAGGER_MS = 60;

const SIZE_RANK: Record<ItemSize, number> = { XS: 1, S: 2, M: 3, L: 4, XL: 5 };

type Mode = 'price' | 'weight' | 'size';
type ModeConfig = {
  label: string;
  icon: LucideIcon;
  getScore: (item: Item) => number | null;
  formatValue: (item: Item, rate: number) => string;
};

const MODES: Record<Mode, ModeConfig> = {
  price: {
    label: 'By Price',
    icon: DollarSign,
    getScore: (item) => (item.purchasePrice > 0 ? item.purchasePrice : null),
    formatValue: (item, rate) => formatUsdAsMoney(item.purchasePrice, rate),
  },
  weight: {
    label: 'By Weight',
    icon: Weight,
    getScore: (item) => (item.weight > 0 ? item.weight : null),
    formatValue: (item) => `${item.weight.toFixed(1)} kg`,
  },
  size: {
    label: 'By Size',
    icon: Maximize2,
    getScore: (item) => (isItemSize(item.size) ? SIZE_RANK[item.size] : null),
    formatValue: (item) => item.size,
  },
};

const MODE_KEYS: Mode[] = ['price', 'weight', 'size'];

const NAV_BUTTON_CLASS =
  'rounded-lg p-1.5 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground';

type OrbitGroup = {
  orbitIndex: number;
  radius: number;
  period: number;
  items: { item: Item; value: string }[];
};

type ItemTopOrbitsCompactCardProps = {
  items: Item[];
  photoByItemId?: ReadonlyMap<string, string>;
};

const ItemTopOrbitsCompactCard: React.FC<ItemTopOrbitsCompactCardProps> = ({
  items,
  photoByItemId,
}) => {
  const navigate = useNavigate();
  const rate = useUserStore((s) => s.moneyConversionRate);
  const [modeIndex, setModeIndex] = React.useState(0);

  const orbits = React.useMemo<OrbitGroup[]>(() => {
    const { getScore, formatValue } = MODES[MODE_KEYS[modeIndex]];
    const ranked = items
      .map((item) => ({ item, score: getScore(item) }))
      .filter((x): x is { item: Item; score: number } => x.score !== null)
      .sort((a, b) => b.score - a.score || a.item.name.localeCompare(b.item.name))
      .slice(0, MAX_TOTAL_ITEMS);

    if (ranked.length === 0) return [];

    let cursor = 0;
    return ORBIT_SLICES.map((size, orbitIndex) => {
      const group = ranked.slice(cursor, cursor + size);
      cursor += size;
      return {
        orbitIndex,
        radius: ORBIT_RADII[orbitIndex],
        period: ORBIT_PERIODS[orbitIndex],
        items: group.map(({ item }) => ({ item, value: formatValue(item, rate) })),
      };
    }).filter((o) => o.items.length > 0);
  }, [items, modeIndex, rate]);

  const mode = MODES[MODE_KEYS[modeIndex]];
  const ModeIcon = mode.icon;
  const prev = () => setModeIndex((i) => (i - 1 + MODE_KEYS.length) % MODE_KEYS.length);
  const next = () => setModeIndex((i) => (i + 1) % MODE_KEYS.length);

  let globalIndex = 0;

  return (
    <div className="flex flex-col overflow-hidden rounded-2xl border border-border bg-card shadow-sm select-none w-full">
      <style>{`
        @keyframes orbit-spin {
          from { transform: rotate(0deg); }
          to   { transform: rotate(360deg); }
        }
        @keyframes orbit-counter {
          from { transform: rotate(0deg); }
          to   { transform: rotate(-360deg); }
        }
        @keyframes orbit-item-appear {
          from { opacity: 0; transform: scale(0.4); }
          to   { opacity: 1; transform: scale(1); }
        }
      `}</style>

      <div className="flex items-center justify-between px-2 pb-1 pt-3">
        <button type="button" onClick={prev} className={NAV_BUTTON_CLASS}>
          <ChevronLeft className="size-4" />
        </button>
        <span className="text-xs font-medium text-muted-foreground">{mode.label}</span>
        <button type="button" onClick={next} className={NAV_BUTTON_CLASS}>
          <ChevronRight className="size-4" />
        </button>
      </div>

      <div className="relative shrink-0 mx-auto" style={{ width: AREA_W, height: AREA_H }}>
        <svg
          className="pointer-events-none absolute inset-0"
          width={AREA_W}
          height={AREA_H}
          aria-hidden="true"
        >
          {orbits.map((o) => (
            <circle
              key={o.orbitIndex}
              cx={CX}
              cy={CY}
              r={o.radius}
              fill="none"
              stroke={RING_STROKE}
              strokeWidth={RING_STROKE_WIDTH}
              strokeDasharray={RING_DASH}
            />
          ))}
        </svg>

        <div
          className="absolute flex items-center justify-center rounded-full bg-muted text-muted-foreground"
          style={{
            width: CENTER_DIAMETER,
            height: CENTER_DIAMETER,
            left: CX - CENTER_DIAMETER / 2,
            top: CY - CENTER_DIAMETER / 2,
          }}
        >
          <ModeIcon size={CENTER_ICON_SIZE} />
        </div>

        <TooltipProvider>
          {orbits.map((o) => {
            const r = o.radius;
            const period = `${o.period}s`;
            const count = o.items.length;

            return (
              <div
                key={`${modeIndex}-${o.orbitIndex}`}
                className="absolute"
                style={{
                  left: CX,
                  top: CY,
                  width: 0,
                  height: 0,
                  transformOrigin: '0 0',
                  animation: `orbit-spin ${period} linear infinite`,
                }}
              >
                {o.items.map(({ item, value }, i) => {
                  const avatarSize = ORBIT_AVATAR_SIZES[o.orbitIndex];
                  const avatarHalf = ORBIT_AVATAR_HALVES[o.orbitIndex];
                  const theta = (2 * Math.PI * i) / count;
                  const localX = r * Math.sin(theta) - avatarHalf;
                  const localY = -r * Math.cos(theta) - avatarHalf;
                  const appearDelay = `${globalIndex * APPEAR_STAGGER_MS}ms`;
                  globalIndex++;

                  return (
                    <div
                      key={item.id}
                      className="absolute"
                      style={{
                        left: localX,
                        top: localY,
                        transformOrigin: `${avatarHalf}px ${avatarHalf}px`,
                        animation: `orbit-counter ${period} linear infinite`,
                      }}
                    >
                      <div
                        style={{
                          opacity: 0,
                          animation: `orbit-item-appear ${APPEAR_DURATION_S}s ease ${appearDelay} forwards`,
                        }}
                      >
                        <Tooltip>
                          <TooltipTrigger asChild>
                            <button
                              type="button"
                              className="cursor-pointer rounded-full"
                              onClick={() => navigate(routes.inventoryItem(item.id))}
                            >
                              <ItemAvatar
                                item={item}
                                photo={photoByItemId?.get(item.id)}
                                size={avatarSize}
                              />
                            </button>
                          </TooltipTrigger>
                          <TooltipContent side="top">
                            <span className="font-medium">{item.name}</span>
                            <span className="text-background/60">·</span>
                            <span>{value}</span>
                          </TooltipContent>
                        </Tooltip>
                      </div>
                    </div>
                  );
                })}
              </div>
            );
          })}
        </TooltipProvider>
      </div>
    </div>
  );
};

export default ItemTopOrbitsCompactCard;
