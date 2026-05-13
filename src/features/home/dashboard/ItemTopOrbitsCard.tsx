import React from 'react';
import { useNavigate } from 'react-router-dom';
import { DollarSign, Weight, Maximize2, ChevronLeft, ChevronRight } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import type { Item } from '../../../db';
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

// === Card layout ===
const CARD_W = 420;
const AREA_W = 420;
const AREA_H = 420;
const CX = 210; // orbit center x
const CY = 215; // orbit center y (slightly below geometric center to leave room above)

// === Orbit configuration ===
// Fixed slices: top 3 on innermost, next 5 on second, next 7 on outermost (15 total).
const ORBIT_SLICES = [3, 5, 7] as const;
const MAX_TOTAL_ITEMS = ORBIT_SLICES.reduce((a, b) => a + b, 0);

// Orbit radii from innermost (best) → outermost (worst).
const ORBIT_RADII = [Math.round(AREA_W / 8), Math.round(AREA_W / 4), Math.round(AREA_W / 2.5)];

// Kepler-like periods (T ∝ r^1.5) so inner orbits move faster than outer ones.
const ORBIT_PERIODS = ORBIT_RADII.map((r) => +(50 * (r / ORBIT_RADII[0]) ** 1.5).toFixed(1));

// === Visuals ===
const CENTER_DIAMETER = 44; // outer disc that holds the mode icon
const CENTER_ICON_SIZE = 20; // lucide icon size inside the disc
// Avatar size decreases per orbit: innermost (best) is largest.
// Sizes: lg = 40px, md = 48px, sm = 24px → halves used for centering.
const ORBIT_AVATAR_SIZES = ['lg', 'md', 'sm'] as const;
const ORBIT_AVATAR_HALVES = [20, 24, 12] as const; // lg=40/2, md=48/2, sm=24/2
const RING_STROKE = 'var(--border)';
const RING_STROKE_WIDTH = 1;
const RING_DASH = '4 6'; // dasharray for orbit path
const RING_OPACITY = 1; //0.7

// === Animation ===
const APPEAR_DURATION_S = 0.35;
const APPEAR_STAGGER_MS = 60;

// === Modes ===
const SIZE_RANK: Record<ItemSize, number> = { XS: 1, S: 2, M: 3, L: 4, XL: 5 };

type Mode = 'price' | 'weight' | 'size';

type ModeConfig = {
  label: string;
  icon: LucideIcon;
  // Returns null when the item can't be ranked in this mode (e.g. no weight set).
  getScore: (item: Item) => number | null;
  formatValue: (item: Item) => string;
};

const MODES: Record<Mode, ModeConfig> = {
  price: {
    label: 'By Price',
    icon: DollarSign,
    getScore: (item) => (item.purchasePrice > 0 ? item.purchasePrice : null),
    formatValue: (item) => {
      const v = item.purchasePrice;
      return v >= 1000 ? `$${(v / 1000).toFixed(0)}k` : `$${v}`;
    },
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

// === Reusable element classNames (kept out of the template for readability) ===
const NAV_BUTTON_CLASS =
  'rounded-lg p-1.5 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground';

// === Types ===
type OrbitGroup = {
  orbitIndex: number;
  radius: number;
  period: number;
  items: { item: Item; value: string }[];
};

type ItemTopOrbitsCardProps = {
  items: Item[];
  photoByItemId?: ReadonlyMap<string, string>;
};

const ItemTopOrbitsCard: React.FC<ItemTopOrbitsCardProps> = ({ items, photoByItemId }) => {
  const navigate = useNavigate();
  const [modeIndex, setModeIndex] = React.useState(0);

  const orbits = React.useMemo<OrbitGroup[]>(() => {
    const { getScore, formatValue } = MODES[MODE_KEYS[modeIndex]];
    const ranked = items
      .map((item) => ({ item, score: getScore(item) }))
      .filter((x): x is { item: Item; score: number } => x.score !== null)
      .sort((a, b) => b.score - a.score || a.item.name.localeCompare(b.item.name))
      .slice(0, MAX_TOTAL_ITEMS);

    if (ranked.length === 0) return [];

    // Slice into fixed-size groups: top 3 → orbit 0, next 5 → orbit 1, next 7 → orbit 2.
    let cursor = 0;
    return ORBIT_SLICES.map((size, orbitIndex) => {
      const group = ranked.slice(cursor, cursor + size);
      cursor += size;
      return {
        orbitIndex,
        radius: ORBIT_RADII[orbitIndex],
        period: ORBIT_PERIODS[orbitIndex],
        items: group.map(({ item }) => ({ item, value: formatValue(item) })),
      };
    }).filter((o) => o.items.length > 0);
  }, [items, modeIndex]);

  const mode = MODES[MODE_KEYS[modeIndex]];
  const ModeIcon = mode.icon;
  const prev = () => setModeIndex((i) => (i - 1 + MODE_KEYS.length) % MODE_KEYS.length);
  const next = () => setModeIndex((i) => (i + 1) % MODE_KEYS.length);

  // Linear index across all orbits — used to stagger the appear animation
  // so items pop in one after another (innermost first).
  let globalIndex = 0;

  return (
    <div
      className="flex flex-col overflow-hidden rounded-2xl border border-border bg-card shadow-sm select-none"
      style={{ width: CARD_W }}
    >
      <style>{`
        /* Pivot rotates the whole orbit (and all children) around (CX, CY). */
        @keyframes orbit-spin {
          from { transform: rotate(0deg); }
          to   { transform: rotate(360deg); }
        }
        /* Each item counter-rotates around its own center to stay upright
           while the parent pivot spins. Same period → exact cancellation. */
        @keyframes orbit-counter {
          from { transform: rotate(0deg); }
          to   { transform: rotate(-360deg); }
        }
        @keyframes orbit-item-appear {
          from { opacity: 0; transform: scale(0.4); }
          to   { opacity: 1; transform: scale(1); }
        }
      `}</style>

      {/* Mode nav */}
      <div className="flex items-center justify-between px-2 pb-1 pt-3">
        <button type="button" onClick={prev} className={NAV_BUTTON_CLASS}>
          <ChevronLeft className="size-4" />
        </button>
        <span className="text-xs font-medium text-muted-foreground">{mode.label}</span>
        <button type="button" onClick={next} className={NAV_BUTTON_CLASS}>
          <ChevronRight className="size-4" />
        </button>
      </div>

      {/* Orbit area */}
      <div className="relative shrink-0" style={{ width: AREA_W, height: AREA_H }}>
        {/* Dashed orbit rings — one per active orbit. */}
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
              opacity={RING_OPACITY}
            />
          ))}
        </svg>

        {/* Center icon — represents the active mode */}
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

        {/* Orbits with their items.
            Key includes modeIndex so the whole subtree remounts on mode change —
            this resets all spin/counter animations to phase 0 in sync. */}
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
                  // Evenly spaced angles around the orbit. Item 0 starts at 12 o'clock.
                  const theta = (2 * Math.PI * i) / count;
                  // Local position inside the (unrotated) pivot:
                  //   x = r * sin(θ),  y = -r * cos(θ)
                  // Subtract avatarHalf so the avatar is positioned by its center.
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
                        // Counter-rotate around the avatar's own center to keep it upright.
                        transformOrigin: `${avatarHalf}px ${avatarHalf}px`,
                        animation: `orbit-counter ${period} linear infinite`,
                      }}
                    >
                      {/* Separate wrapper for the appear animation so its `transform: scale(...)`
                          doesn't conflict with the counter-rotate's `transform: rotate(...)`. */}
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

export default ItemTopOrbitsCard;
