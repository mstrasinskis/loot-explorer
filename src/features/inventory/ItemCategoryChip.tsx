import type { LucideIcon } from 'lucide-react';
import {
  Amphora,
  Archive,
  Armchair,
  Bike,
  BookOpen,
  Briefcase,
  Cable,
  CircleHelp,
  Dumbbell,
  FishingRod,
  Hammer,
  PawPrint,
  ScanHeart,
  Shirt,
  SprayCan,
  SportShoe,
  TabletSmartphone,
  TowelRack,
  Utensils,
  Watch,
  WashingMachine,
} from 'lucide-react';
import { Badge } from '../../components/ui/badge';
import {
  ITEM_CATEGORIES,
  getItemCategoryDetails,
  type ItemCategory,
  type ItemCategoryIconName,
} from '../../itemCategory';

type ChipSize = 'default' | 'lg' | 'xl';

const sizeClass: Record<ChipSize, string> = {
  default: 'gap-1',
  lg: 'h-auto px-3 py-1 text-xs gap-1.5',
  xl: 'h-auto px-3.5 py-1.5 text-sm gap-1.5',
};

const iconSizeClass: Record<ChipSize, string> = {
  default: 'size-3 shrink-0',
  lg: 'size-3.5 shrink-0',
  xl: 'size-4 shrink-0',
};

const ICON_MAP: Record<ItemCategoryIconName, LucideIcon> = {
  shirt: Shirt,
  watch: Watch,
  briefcase: Briefcase,
  'tablet-smartphone': TabletSmartphone,
  cable: Cable,
  utensils: Utensils,
  'washing-machine': WashingMachine,
  armchair: Armchair,
  amphora: Amphora,
  'towel-rack': TowelRack,
  'book-open': BookOpen,
  'scan-heart': ScanHeart,
  'spray-can': SprayCan,
  'fishing-rod': FishingRod,
  dumbbell: Dumbbell,
  bike: Bike,
  hammer: Hammer,
  'paw-print': PawPrint,
  archive: Archive,
  'sport-shoe': SportShoe,
  'circle-help': CircleHelp,
};

type ItemCategoryChipProps = {
  category: ItemCategory;
  size?: ChipSize;
  testId?: string;
};

const ItemCategoryChip: React.FC<ItemCategoryChipProps> = ({
  category,
  size = 'default',
  testId,
}) => {
  const details = getItemCategoryDetails(category);
  const Icon = ICON_MAP[details.icon];
  return (
    <Badge variant="secondary" className={sizeClass[size]} data-test-id={testId}>
      <Icon className={iconSizeClass[size]} aria-hidden="true" />
      {details.label}
    </Badge>
  );
};

export const CATEGORY_SELECT_OPTIONS_WITH_ICONS = [...ITEM_CATEGORIES]
  .sort((a, b) => {
    if (a.key === 'other') return 1;
    if (b.key === 'other') return -1;
    return a.label.localeCompare(b.label);
  })
  .map((c) => {
    const Icon = ICON_MAP[c.icon];
    return {
      value: c.key as ItemCategory,
      label: (
        <span className="flex items-center gap-1.5">
          <Icon className="size-3.5 shrink-0" aria-hidden="true" />
          {c.label}
        </span>
      ),
    };
  });

export default ItemCategoryChip;
