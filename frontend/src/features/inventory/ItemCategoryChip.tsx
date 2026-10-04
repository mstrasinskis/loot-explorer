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
import { ITEM_CATEGORY_LABELS, type ItemCategory } from '../../item/itemCategory';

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

export const CATEGORY_ICONS: Record<ItemCategory, LucideIcon> = {
  accessories: Watch,
  bags: Briefcase,
  paper: BookOpen,
  cable: Cable,
  clothing: Shirt,
  storage: Archive,
  electronics: TabletSmartphone,
  footwear: SportShoe,
  furniture: Armchair,
  care: ScanHeart,
  hobbies: FishingRod,
  home: Amphora,
  kitchen: Utensils,
  textiles: TowelRack,
  mobility: Bike,
  pets: PawPrint,
  sports: Dumbbell,
  tools: Hammer,
  cleaning: SprayCan,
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

export default ItemCategoryChip;
