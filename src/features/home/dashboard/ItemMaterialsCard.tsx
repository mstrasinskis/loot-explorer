import React from 'react';
import { Label, Pie, PieChart } from 'recharts';
import type { Item } from '../../../db';
import type { ItemMaterial } from '../../inventory/itemFormSchema';
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from '../../../components/ui/chart';
import ItemMaterialIcon from '../../inventory/ItemMaterialIcon';

const MATERIAL_LABELS: Record<ItemMaterial, string> = {
  canvas: 'Canvas',
  ceramic: 'Ceramic',
  cotton: 'Cotton',
  glass: 'Glass',
  leather: 'Leather',
  metal: 'Metal',
  mixed: 'Mixed',
  paper: 'Paper',
  plastic: 'Plastic',
  rubber: 'Rubber',
  synthetic: 'Synthetic',
  wood: 'Wood',
  wool: 'Wool',
};

type ItemMaterialsCardProps = {
  items: Item[];
};

const ItemMaterialsCard: React.FC<ItemMaterialsCardProps> = ({ items }) => {
  const chartData = React.useMemo(() => {
    const counts = new Map<string, number>();
    for (const item of items) {
      if (item.material) {
        counts.set(item.material, (counts.get(item.material) ?? 0) + 1);
      }
    }
    const sorted = Array.from(counts.entries())
      .filter(([, count]) => count > 0)
      .sort((a, b) => b[1] - a[1]);
    const total = sorted.reduce((s, [, c]) => s + c, 0);
    const threshold = total * 0.03;
    const main: typeof sorted = [];
    let otherCount = 0;
    for (const entry of sorted) {
      if (entry[1] >= threshold) main.push(entry);
      else otherCount += entry[1];
    }
    const result = main.map(([material, count]) => ({
      material,
      count,
      fill: `var(--color-${material})`,
    }));
    if (otherCount > 0)
      result.push({ material: 'other', count: otherCount, fill: 'var(--color-other)' });
    return result;
  }, [items]);

  const chartConfig = React.useMemo((): ChartConfig => {
    const mainEntries = chartData.filter((d) => d.material !== 'other');
    return Object.fromEntries([
      ...mainEntries.map(({ material }, index) => [
        material,
        {
          label: MATERIAL_LABELS[material as ItemMaterial] ?? material,
          color: `hsl(${Math.round((index * 360) / mainEntries.length)}, 62%, 52%)`,
          icon: () => <ItemMaterialIcon material={material} />,
        },
      ]),
      ['other', { label: 'Other', color: 'hsl(0, 0%, 85%)' }],
    ]);
  }, [chartData]);

  return (
    <div className="w-[260px] rounded-2xl border border-border bg-card p-4 shadow-sm">
      <ChartContainer config={chartConfig} className="h-[210px] w-full">
        <PieChart>
          <Pie
            data={chartData}
            dataKey="count"
            nameKey="material"
            innerRadius={52}
            outerRadius={78}
            paddingAngle={2}
          >
            <Label
              value="Materials"
              position="center"
              style={{ fontSize: 12, fontWeight: 500, fill: 'hsl(var(--muted-foreground))' }}
            />
          </Pie>
          <ChartTooltip content={<ChartTooltipContent nameKey="material" hideLabel />} />
        </PieChart>
      </ChartContainer>
    </div>
  );
};

export default ItemMaterialsCard;
