import React from "react";
import { useNavigate } from "react-router-dom";
import { Treemap, hierarchy } from "@visx/hierarchy";
import { treemapSquarify } from "@visx/hierarchy";
import type { Item } from "../../../db";
import { isItemSize } from "../../../itemSize";
import { getItemVolumeLiters } from "../../../utils/itemVolume";
import { normalizeItemColor, ITEM_COLOR_HEX } from "../../../itemColor";
import ItemAvatar from "../../item/ItemAvatar";
import { DashboardLabel } from "./DashboardText";

const HEIGHT = 280;
const WIDTH = 620; // fallback until ResizeObserver fires
const CARD_PADDING_TOTAL = 16 * 2;

type Leaf = { item: Item; size: number; color: string; opacity: number };
type RootDatum = { children: Leaf[] };

type Tooltip = { item: Item; x: number; y: number };

type ItemTreemapCardProps = {
  items: Item[];
  photoByItemId: ReadonlyMap<string, string>;
};

const ItemTreemapCard: React.FC<ItemTreemapCardProps> = ({
  items,
  photoByItemId,
}) => {
  const navigate = useNavigate();
  const sizerRef = React.useRef<HTMLDivElement>(null);
  const svgRef = React.useRef<SVGSVGElement>(null);
  const [size, setSize] = React.useState({ width: WIDTH, height: HEIGHT });
  const [tooltip, setTooltip] = React.useState<Tooltip | null>(null);

  React.useLayoutEffect(() => {
    const el = sizerRef.current;
    if (!el) return;
    const measure = () => setSize({ width: el.clientWidth, height: HEIGHT });
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const root = React.useMemo(() => {
    const validItems = items.filter((item) => isItemSize(item.size))

    const weightRangeBySize = new Map<string, { min: number; max: number }>()
    for (const item of validItems) {
      const w = item.weight ?? 0
      const r = weightRangeBySize.get(item.size) ?? { min: w, max: w }
      weightRangeBySize.set(item.size, { min: Math.min(r.min, w), max: Math.max(r.max, w) })
    }

    const leaves: Leaf[] = validItems.map((item) => {
      const w = item.weight ?? 0
      const { min, max } = weightRangeBySize.get(item.size)!
      const opacity = max === min ? .85 : 0.35 + 0.5 * (w - min) / (max - min)
      return {
        item,
        size: Math.sqrt(getItemVolumeLiters(item.size)),
        color: ITEM_COLOR_HEX[normalizeItemColor(item.color)],
        opacity,
      }
    });

    return hierarchy<RootDatum | Leaf>({ children: leaves })
      .sum((d) => ("size" in d ? d.size : 0))
      .sort((a, b) => (b.value ?? 0) - (a.value ?? 0));
  }, [items]);

  if (items.length === 0) return null;

  return (
    <div className="relative w-full rounded-2xl border border-border bg-card p-4 shadow-sm">
      <DashboardLabel className="mt-0 mb-2 block text-center">
        Items
      </DashboardLabel>
      <div ref={sizerRef} style={{ position: 'relative', height: HEIGHT }}>
        <svg
          ref={svgRef}
          width={size.width - CARD_PADDING_TOTAL}
          height={size.height}
          className="overflow-hidden rounded-lg"
          onMouseLeave={() => setTooltip(null)}
        >
          <Treemap
            root={root}
            size={[size.width - CARD_PADDING_TOTAL, size.height]}
            tile={treemapSquarify}
            padding={2}
            round
          >
            {(treemap) =>
              treemap.descendants().map((node) => {
                const d = node.data as Leaf;
                if (!d.item) return null;
                const nodeWidth = node.x1 - node.x0;
                const nodeHeight = node.y1 - node.y0;
                return (
                  <rect
                    key={d.item.id}
                    x={node.x0}
                    y={node.y0}
                    width={nodeWidth}
                    height={nodeHeight}
                    fill={d.color}
                    opacity={d.opacity}
                    rx={3}
                    style={{ cursor: "pointer" }}
                    onClick={() => navigate(`/item/${d.item.id}`)}
                    onMouseEnter={(e) => {
                      const cardRect = svgRef
                        .current!.closest(".rounded-2xl")!
                        .getBoundingClientRect();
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
          <ItemAvatar
            item={tooltip.item}
            photo={photoByItemId.get(tooltip.item.id)}
            size="lg"
          />
          {tooltip.item.name}
        </div>
      )}
    </div>
  );
};

export default ItemTreemapCard;
