import React from 'react';
import { ArrowDown, ArrowUp, ArrowUpDown, Copy, Check } from 'lucide-react';
import { getAnnualUsageFrequencyLabel } from '../../../annualUsageFrequency';
import type { Item } from '../../../db';
import { formatVolumeDimensions, hasVolumeDimensions } from '../../../itemVolumeEstimate';
import { normalizeAnnualUpkeep } from '../../../utils/itemCostUtils';
import { formatUsdAsMoney } from '../../../utils/moneyUtils';
import ItemAvatar from '../../inventory/ItemAvatar';
import PresentIcon from '../../inventory/PresentIcon';
import ItemCategoryChip from '../../inventory/ItemCategoryChip';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '../../../components/ui/table';
import { formatItemAge } from './homeItemListUtils';
import { useUserStore } from '../../../store';

type SortKey =
  | 'name'
  | 'category'
  | 'frequency'
  | 'age'
  | 'price'
  | 'costPerUse'
  | 'size'
  | 'weight';
type SortDir = 'asc' | 'desc';

const itemVolume = (item: Item) => {
  const { width, height, depth } = item.volumeEstimate.dimensionsCm;
  return width * height * depth;
};

const formatDimensions = (item: Item): string =>
  hasVolumeDimensions(item.volumeEstimate) ? formatVolumeDimensions(item.volumeEstimate) : '—';

function sortItems(
  items: Item[],
  costPerUseById: ReadonlyMap<string, number>,
  key: SortKey,
  dir: SortDir,
): Item[] {
  const mul = dir === 'asc' ? 1 : -1;
  return [...items].sort((a, b) => {
    let diff = 0;
    switch (key) {
      case 'name':
        diff = a.name.localeCompare(b.name);
        break;
      case 'category':
        diff = a.category.localeCompare(b.category);
        break;
      case 'frequency':
        diff = (a.annualUsageFrequency ?? 0) - (b.annualUsageFrequency ?? 0);
        break;
      case 'age':
        diff = (a.purchaseDate ?? 0) - (b.purchaseDate ?? 0);
        break;
      case 'price':
        diff = (a.purchasePrice ?? 0) - (b.purchasePrice ?? 0);
        break;
      case 'costPerUse':
        diff = (costPerUseById.get(a.id) ?? 0) - (costPerUseById.get(b.id) ?? 0);
        break;
      case 'size':
        diff = itemVolume(a) - itemVolume(b);
        break;
      case 'weight':
        diff = a.weight - b.weight;
        break;
    }
    return diff * mul;
  });
}

type SortableHeadProps = {
  sortKey: SortKey;
  current: SortKey | null;
  dir: SortDir;
  onSort: (key: SortKey) => void;
  children: React.ReactNode;
  className?: string;
};

function SortableHead({ sortKey, current, dir, onSort, children, className }: SortableHeadProps) {
  const active = current === sortKey;
  const Icon = active ? (dir === 'asc' ? ArrowUp : ArrowDown) : ArrowUpDown;
  return (
    <TableHead className={className}>
      <button
        type="button"
        className="flex items-center gap-1 whitespace-nowrap hover:text-foreground transition-colors"
        onClick={() => onSort(sortKey)}
      >
        {children}
        <Icon
          className={`size-3 shrink-0 ${active ? 'text-foreground' : 'text-muted-foreground/50'}`}
        />
      </button>
    </TableHead>
  );
}

function CopyCell({ item }: { item: Item }) {
  const [copied, setCopied] = React.useState(false);
  const timerRef = React.useRef<ReturnType<typeof setTimeout> | null>(null);

  React.useEffect(() => () => clearTimeout(timerRef.current ?? undefined), []);

  const handleCopy = (e: React.MouseEvent) => {
    e.stopPropagation();
    const { thumbnail: _thumbnail, ...fields } = item;
    void navigator.clipboard.writeText(JSON.stringify(fields, null, 2)).then(() => {
      setCopied(true);
      clearTimeout(timerRef.current ?? undefined);
      timerRef.current = setTimeout(() => setCopied(false), 1500);
    });
  };

  return (
    <TableCell onClick={(e) => e.stopPropagation()}>
      <button
        type="button"
        onClick={handleCopy}
        className="flex items-center gap-1 rounded px-2 py-1 text-xs text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
        title="Copy as JSON"
      >
        {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
      </button>
    </TableCell>
  );
}

type HomeItemTableProps = {
  items: Item[];
  photoByItemId: ReadonlyMap<string, string>;
  costPerUseById: ReadonlyMap<string, number>;
  onOpen: (id: string) => void;
};

const HomeItemTable: React.FC<HomeItemTableProps> = ({
  items,
  photoByItemId,
  costPerUseById,
  onOpen,
}) => {
  const rate = useUserStore((s) => s.moneyConversionRate);
  const [sortKey, setSortKey] = React.useState<SortKey | null>(null);
  const [sortDir, setSortDir] = React.useState<SortDir>('asc');

  const handleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortKey(key);
      setSortDir('asc');
    }
  };

  const sortedItems = React.useMemo(
    () => (sortKey ? sortItems(items, costPerUseById, sortKey, sortDir) : items),
    [items, costPerUseById, sortKey, sortDir],
  );

  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead className="w-12" />
          <SortableHead sortKey="name" current={sortKey} dir={sortDir} onSort={handleSort}>
            Name
          </SortableHead>
          <SortableHead sortKey="category" current={sortKey} dir={sortDir} onSort={handleSort}>
            Category
          </SortableHead>
          <SortableHead sortKey="frequency" current={sortKey} dir={sortDir} onSort={handleSort}>
            Usage Frequency
          </SortableHead>
          <SortableHead sortKey="age" current={sortKey} dir={sortDir} onSort={handleSort}>
            Age
          </SortableHead>
          <SortableHead sortKey="price" current={sortKey} dir={sortDir} onSort={handleSort}>
            Price
          </SortableHead>
          <SortableHead sortKey="costPerUse" current={sortKey} dir={sortDir} onSort={handleSort}>
            Cost / Use
          </SortableHead>
          <SortableHead sortKey="size" current={sortKey} dir={sortDir} onSort={handleSort}>
            Size
          </SortableHead>
          <SortableHead sortKey="weight" current={sortKey} dir={sortDir} onSort={handleSort}>
            Weight
          </SortableHead>
          <TableHead />
        </TableRow>
      </TableHeader>
      <TableBody>
        {sortedItems.map((item) => {
          const annualUpkeep = normalizeAnnualUpkeep(item.annualUpkeep);
          const isPresent = item.isPresent === true;
          const priceLabel = formatUsdAsMoney(item.purchasePrice || 0, rate);
          const upkeepLabel =
            annualUpkeep > 0 ? `(upkeep ${formatUsdAsMoney(annualUpkeep, rate)}/yr)` : null;
          const costPerUse = costPerUseById.get(item.id) ?? 0;

          return (
            <TableRow
              key={item.id}
              className="cursor-pointer"
              onClick={() => onOpen(item.id)}
              data-test-id={`item-table-row-${item.id}`}
            >
              <TableCell>
                <ItemAvatar item={item} photo={photoByItemId.get(item.id)} size="sm" />
              </TableCell>
              <TableCell className="max-w-36 font-medium">
                <span className="block truncate">{item.name}</span>
              </TableCell>
              <TableCell>
                <ItemCategoryChip category={item.category} />
              </TableCell>
              <TableCell className="whitespace-nowrap text-xs">
                {getAnnualUsageFrequencyLabel(item.annualUsageFrequency)}
              </TableCell>
              <TableCell className="whitespace-nowrap text-xs">
                {formatItemAge(item.purchaseDate)}
              </TableCell>
              <TableCell className="whitespace-nowrap text-xs">
                {isPresent ? (
                  <span
                    data-test-id={`item-table-price-${item.id}`}
                    aria-label="Present"
                    title="Present"
                    role="img"
                    className="inline-flex items-center"
                  >
                    <PresentIcon className="size-4" />
                  </span>
                ) : (
                  <span data-test-id={`item-table-price-${item.id}`}>{priceLabel}</span>
                )}
                {upkeepLabel && (
                  <>
                    <br />
                    <span className="text-muted-foreground">{upkeepLabel}</span>
                  </>
                )}
              </TableCell>
              <TableCell className="whitespace-nowrap text-xs">
                {formatUsdAsMoney(costPerUse, rate)}/use
              </TableCell>
              <TableCell className="whitespace-nowrap text-xs">{formatDimensions(item)}</TableCell>
              <TableCell className="whitespace-nowrap text-xs">
                {item.weight > 0 ? `${item.weight} kg` : '—'}
              </TableCell>
              <CopyCell item={item} />
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
};

export default HomeItemTable;
