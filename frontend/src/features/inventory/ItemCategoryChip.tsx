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
} from 'lucide-react';
import { Badge } from '../../components/ui/badge';
import { ITEM_CATEGORIES, ITEM_CATEGORY_LABELS, type ItemCategory } from '../../item/itemCategory';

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

const CATEGORY_ICONS: Record<ItemCategory, LucideIcon> = {
  accessories: Watch,
  bags: Briefcase,
  cable: Cable,
  care: ScanHeart,
  cleaning: SprayCan,
  clothing: Shirt,
  electronics: TabletSmartphone,
  footwear: SportShoe,
  furniture: Armchair,
  hobbies: FishingRod,
  home: Amphora,
  kitchen: Utensils,
  mobility: Bike,
  paper: BookOpen,
  pets: PawPrint,
  sports: Dumbbell,
  storage: Archive,
  textiles: TowelRack,
  tools: Hammer,
  other: CircleHelp,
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
  const Icon = CATEGORY_ICONS[category];
  return (
    <Badge variant="secondary" className={sizeClass[size]} data-test-id={testId}>
      <Icon className={iconSizeClass[size]} aria-hidden="true" />
      {ITEM_CATEGORY_LABELS[category]}
    </Badge>
  );
};

// By label, with "Other" last.
export const CATEGORY_SELECT_OPTIONS_WITH_ICONS = [...ITEM_CATEGORIES]
  .sort((a, b) => {
    if (a === 'other') return 1;
    if (b === 'other') return -1;
    return ITEM_CATEGORY_LABELS[a].localeCompare(ITEM_CATEGORY_LABELS[b]);
  })
  .map((category) => {
    const Icon = CATEGORY_ICONS[category];
    return {
      value: category,
      label: (
        <span className="flex items-center gap-1.5">
          <Icon className="size-3.5 shrink-0" aria-hidden="true" />
          {ITEM_CATEGORY_LABELS[category]}
        </span>
      ),
    };
  });

export default ItemCategoryChip;
