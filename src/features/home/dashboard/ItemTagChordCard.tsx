import React from 'react';
import { Chord, Ribbon } from '@visx/chord';
import { Arc } from '@visx/shape';
import { Group } from '@visx/group';
import type { Item } from '../../../db';
import { DashboardLabel } from './DashboardText';

const SIZE = 300;
const MARGIN = 40;
const RADIUS = SIZE / 2 - MARGIN;
const INNER_RADIUS = RADIUS - 14;
const MIN_CO_OCCUR = 2;
const MAX_TAGS = 12;

const tagColor = (tag: string): string => {
  let hash = 0;
  for (let i = 0; i < tag.length; i++) {
    hash = (hash * 31 + tag.charCodeAt(i)) >>> 0;
  }
  const hue = hash % 360;
  return `hsl(${hue}, 60%, 52%)`;
};

type Tooltip = { from: string; to: string; count: number; x: number; y: number };

type ItemTagChordCardProps = {
  items: Item[];
};

const ItemTagChordCard: React.FC<ItemTagChordCardProps> = ({ items }) => {
  const [tooltip, setTooltip] = React.useState<Tooltip | null>(null);
  const svgRef = React.useRef<SVGSVGElement>(null);

  const { tags, matrix } = React.useMemo(() => {
    // Count tag frequency to pick top N
    const freq = new Map<string, number>();
    for (const item of items) {
      for (const tag of item.tags ?? []) {
        if (tag) freq.set(tag, (freq.get(tag) ?? 0) + 1);
      }
    }
    const tags = Array.from(freq.entries())
      .sort((a, b) => b[1] - a[1])
      .slice(0, MAX_TAGS)
      .map(([tag]) => tag);

    const idx = new Map(tags.map((t, i) => [t, i]));
    const n = tags.length;
    const matrix = Array.from({ length: n }, () => new Array(n).fill(0));

    for (const item of items) {
      const itemTags = (item.tags ?? []).filter((t) => idx.has(t));
      for (let i = 0; i < itemTags.length; i++) {
        for (let j = i + 1; j < itemTags.length; j++) {
          const a = idx.get(itemTags[i]) ?? 0;
          const b = idx.get(itemTags[j]) ?? 0;
          matrix[a][b] += 1;
          matrix[b][a] += 1;
        }
      }
    }

    // Zero out weak connections
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < n; j++) {
        if (matrix[i][j] < MIN_CO_OCCUR) matrix[i][j] = 0;
      }
    }

    return { tags, matrix };
  }, [items]);

  if (tags.length < 2) return null;

  const cx = SIZE / 2;
  const cy = SIZE / 2;

  return (
    <div className="relative w-[300px] rounded-2xl border border-border bg-card p-4 shadow-sm select-none">
      <DashboardLabel className="mt-0 mb-1 block text-center">Tag Relations</DashboardLabel>
      <svg
        ref={svgRef}
        width={SIZE}
        height={SIZE}
        aria-hidden="true"
        onMouseLeave={() => setTooltip(null)}
      >
        <Group top={cy} left={cx}>
          <Chord matrix={matrix} padAngle={0.04} sortSubgroups={(a, b) => b.value - a.value}>
            {({ chords }) => (
              <g>
                {chords.groups.map((group) => (
                  <Arc
                    key={group.index}
                    data={group}
                    innerRadius={INNER_RADIUS}
                    outerRadius={RADIUS}
                    fill={tagColor(tags[group.index])}
                    opacity={0.8}
                  />
                ))}
                {chords.groups.map((group) => {
                  const angle = (group.startAngle + group.endAngle) / 2 - Math.PI / 2;
                  const labelR = RADIUS + 8;
                  const x = labelR * Math.cos(angle);
                  const y = labelR * Math.sin(angle);
                  const tag = tags[group.index];
                  const anchor =
                    Math.abs(angle) < 0.1 || Math.abs(angle - Math.PI) < 0.1
                      ? 'middle'
                      : x > 0
                        ? 'start'
                        : 'end';
                  return (
                    <text
                      key={group.index}
                      x={x}
                      y={y}
                      textAnchor={anchor}
                      dominantBaseline="middle"
                      fontSize={9}
                      fill="hsl(var(--muted-foreground))"
                    >
                      {tag.length > 8 ? `${tag.slice(0, 7)}…` : tag}
                    </text>
                  );
                })}
                {chords.map((chord) => (
                  <Ribbon
                    key={`${chord.source.index}-${chord.target.index}`}
                    chord={chord}
                    radius={INNER_RADIUS}
                    fill={tagColor(tags[chord.source.index])}
                    opacity={0.35}
                    onMouseEnter={(e) => {
                      const cardRect = svgRef.current
                        ?.closest('.relative')
                        ?.getBoundingClientRect();
                      setTooltip({
                        from: tags[chord.source.index],
                        to: tags[chord.target.index],
                        count: chord.source.value,
                        x: e.clientX - cardRect.left,
                        y: e.clientY - cardRect.top,
                      });
                    }}
                    onMouseLeave={() => setTooltip(null)}
                    style={{ cursor: 'default' }}
                  />
                ))}
              </g>
            )}
          </Chord>
        </Group>
      </svg>
      {tooltip && (
        <div
          className="pointer-events-none absolute z-10 grid gap-0.5 rounded-xl bg-popover px-2.5 py-1.5 text-xs text-popover-foreground shadow-lg ring-1 ring-foreground/5"
          style={{ left: tooltip.x + 10, top: tooltip.y - 48 }}
        >
          <span className="font-semibold">
            {tooltip.from} × {tooltip.to}
          </span>
          <span className="text-muted-foreground">{tooltip.count} items together</span>
        </div>
      )}
    </div>
  );
};

export default ItemTagChordCard;
