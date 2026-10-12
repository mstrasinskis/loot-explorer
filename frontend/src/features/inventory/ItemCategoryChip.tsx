import { ITEM_CATEGORY_LABELS, type ItemCategory } from '../../item/itemCategory';
import { CATEGORY_ICONS } from './categoryIcons';
import ItemChip, { type ChipSize } from './ItemChip';

type ItemCategoryChipProps = {
  category: ItemCategory;
  size?: ChipSize;
  testId?: string;
};

const ItemCategoryChip: React.FC<ItemCategoryChipProps> = ({ category, size, testId }) => {
  const Icon = CATEGORY_ICONS[category];
  return (
    <ItemChip variant="default" size={size} icon={<Icon />} testId={testId}>
      {ITEM_CATEGORY_LABELS[category]}
    </ItemChip>
  );
};

export default ItemCategoryChip;
