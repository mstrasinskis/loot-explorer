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
import { ITEM_CATEGORY_LABELS, type ItemCategory } from '../../item/itemCategory';
import ItemChip, { type ChipSize } from './ItemChip';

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

const ItemCategoryChip: React.FC<ItemCategoryChipProps> = ({ category, size, testId }) => {
  const Icon = CATEGORY_ICONS[category];
  return (
    <ItemChip variant="secondary" size={size} icon={<Icon />} testId={testId}>
      {ITEM_CATEGORY_LABELS[category]}
    </ItemChip>
  );
};

export default ItemCategoryChip;
