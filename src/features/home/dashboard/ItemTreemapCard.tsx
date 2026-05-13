import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Treemap, hierarchy } from '@visx/hierarchy';
import { treemapBinary } from '@visx/hierarchy';
import type { Item } from '../../../db';
import { isItemSize } from '../../../itemSize';
import { getItemVolumeLiters } from '../../../utils/itemVolume';
import { normalizeItemColor, ITEM_COLOR_HEX } from '../../../itemColor';
import ItemAvatar from '../../inventory/ItemAvatar';
import { DashboardLabel } from './DashboardText';
import { routes } from '../../../routes';

const FALLBACK_WIDTH = 620;
const FALLBACK_HEIGHT = 280;

type Leaf = { item: Item; size: number; color: string; opacity: number };
type RootDatum = { children: Leaf[] };

type Tooltip = { item: Item; x: number; y: number };

type ItemTreemapCardProps = {
  items: Item[];
  photoByItemId: ReadonlyMap<string, string>;
};

const ItemTreemapCard: React.FC<ItemTreemapCardProps> = ({ items, photoByItemId }) => {
  const navigate = useNavigate();
  const cardRef = React.useRef<HTMLDivElement>(null);
  const sizerRef = React.useRef<HTMLDivElement>(null);
  const [size, setSize] = React.useState({ width: FALLBACK_WIDTH, height: FALLBACK_HEIGHT });
  const [tooltip, setTooltip] = React.useState<Tooltip | null>(null);

  React.useLayoutEffect(() => {
    const el = sizerRef.current;
    if (!el) return;

    const measure = () => setSize({ width: el.clientWidth, height: el.clientHeight });
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const root = React.useMemo(() => {
    const validItems = items.filter((item) => isItemSize(item.size));

    const weightRangeBySize = new Map<string, { min: number; max: number }>();
    for (const item of validItems) {
      const w = item.weight;
      const r = weightRangeBySize.get(item.size) ?? { min: w, max: w };
      weightRangeBySize.set(item.size, { min: Math.min(r.min, w), max: Math.max(r.max, w) });
    }

    const leaves: Leaf[] = validItems.map((item) => {
      const w = item.weight;
      const { min, max } = weightRangeBySize.get(item.size) ?? { min: 0, max: 0 };
      const opacity = max === min ? 0.9 : 0.4 + (0.5 * (w - min)) / (max - min);
      return {
        item,
        size: Math.sqrt(getItemVolumeLiters(item.size)),
        color: ITEM_COLOR_HEX[normalizeItemColor(item.color)],
        opacity,
      };
    });

    return hierarchy<RootDatum | Leaf>({ children: leaves })
      .sum((d) => ('size' in d ? d.size : 0))
      .sort((a, b) => (b.value ?? 0) - (a.value ?? 0));
  }, [items]);

  if (items.length === 0) return null;

  return (
    <div
      ref={cardRef}
      className="relative flex h-full w-full flex-col rounded-2xl border border-border bg-card p-4 shadow-sm"
    >
      <DashboardLabel className="mt-0 mb-2 block text-center">Items</DashboardLabel>
      <div ref={sizerRef} className="relative flex-1 min-h-0 overflow-hidden">
        <svg
          width={size.width}
          height={size.height}
          aria-hidden="true"
          className="overflow-hidden rounded-lg"
          onMouseLeave={() => setTooltip(null)}
        >
          <Treemap
            root={root}
            size={[size.width, size.height]}
            tile={treemapBinary}
            padding={3}
            round
          >
            {(treemap) =>
              treemap.descendants().map((node) => {
                const d = node.data as Leaf;
                if (!d.item) return null;
                const nodeWidth = node.x1 - node.x0;
                const nodeHeight = node.y1 - node.y0;
                return (
                  // biome-ignore lint/a11y/useSemanticElements: SVG rect cannot be replaced by button
                  <rect
                    key={d.item.id}
                    x={node.x0}
                    y={node.y0}
                    width={nodeWidth}
                    height={nodeHeight}
                    fill={d.color}
                    opacity={d.opacity}
                    rx={5}
                    role="button"
                    tabIndex={0}
                    style={{ cursor: 'pointer' }}
                    onClick={() => navigate(routes.inventoryItem(d.item.id))}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ')
                        navigate(routes.inventoryItem(d.item.id));
                    }}
                    onMouseEnter={(e) => {
                      const cardRect = cardRef.current?.getBoundingClientRect();
                      setTooltip({
                        item: d.item,
                        x: e.clientX - cardRect.left,
                        y: e.clientY - cardRect.top,
                      });
                    }}
                  />
                );
              })
            }
          </Treemap>
        </svg>
      </div>
      {tooltip && (
        <div
          className="pointer-events-none absolute z-10 flex items-center gap-2 rounded-xl bg-popover px-2.5 py-1.5 text-xs font-semibold text-popover-foreground shadow-lg ring-1 ring-foreground/5"
          style={{ left: tooltip.x + 12, top: tooltip.y - 36 }}
        >
          <ItemAvatar item={tooltip.item} photo={photoByItemId.get(tooltip.item.id)} size="lg" />
          {tooltip.item.name}
        </div>
      )}
    </div>
  );
};

export default ItemTreemapCard;
