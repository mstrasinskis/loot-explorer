import type React from 'react';
import { getAnnualUsageFrequencyLabel } from '../../../annualUsageFrequency';
import type { Item } from '../../../itemTypes';
import { PRESENT_LABEL } from '../../../itemPresent';
import ColorSwatch from '../../inventory/ColorSwatch';
import ItemDetailChip from '../../inventory/ItemDetailChip';
import ItemMaterialChip from '../../inventory/ItemMaterialChip';
import ItemSizeChip from '../../inventory/ItemSizeChip';
import ItemCategoryChip from '../../inventory/ItemCategoryChip';
import ItemTagChip from '../../inventory/ItemTagChip';
import ItemWeightChip from '../../inventory/ItemWeightChip';
import PresentBadge from '../../inventory/PresentBadge';
import ContainerBadge from '../../inventory/ContainerBadge';
import ItemAvatar from '../../inventory/ItemAvatar';
import { formatItemAge } from './homeItemListUtils';
import { normalizeAnnualUpkeep } from '../../../utils/itemCostUtils';
import { Card, CardContent, CardFooter, CardHeader } from '../../../components/ui/card';
import { MoneyAmount } from '../../../components/MoneyIcon';
import { useUserStore } from '../../../store';

type HomeItemCardProps = {
  item: Item;
  itemPhoto?: string;
  isCompactHomeView: boolean;
  monthlyOwnershipCost: number;
  costPerUse: number;
  onOpen: (id: string) => void;
  onDelete: (id: string) => void;
};

const HomeItemCard: React.FC<HomeItemCardProps> = ({
  item,
  itemPhoto,
  isCompactHomeView,
  monthlyOwnershipCost,
  costPerUse,
  onOpen,
}) => {
  const annualUpkeep = normalizeAnnualUpkeep(item.annualUpkeep);
  const rate = useUserStore((s) => s.moneyConversionRate);

  return (
    <button
      type="button"
      className="block w-full cursor-pointer text-left"
      onClick={() => onOpen(item.id)}
      data-test-id={`item-card-${item.id}`}
    >
      {isCompactHomeView && <ItemAvatar item={item} photo={itemPhoto} />}
      {!isCompactHomeView && (
        <Card className="relative">
          {itemPhoto ? (
            <img
              data-test-id={`item-thumbnail-${item.id}`}
              src={itemPhoto}
              alt={item.name}
              // className="w-full h-full object-cover rounded-full group-hover:scale-105 transition-transform duration-500"
              className="relative z-20 aspect-video w-full object-cover"
            />
          ) : (
            <div className="flex h-full w-full items-center justify-center rounded-full bg-slate-300 text-slate-500 dark:bg-slate-700 dark:text-slate-300">
              <span className="text-4xl">📦</span>
            </div>
          )}
          <CardHeader>
            <div className="flex items-center gap-2 truncate text-[11px]">
              <ColorSwatch
                color={item.color}
                testId={`item-color-${item.id}`}
                className="h-3.5 w-3.5 shrink-0"
              />
              <h3
                data-test-id={`item-name-${item.id}`}
                className="theme-heading min-w-0 truncate text-sm font-bold"
              >
                {item.name}
              </h3>
            </div>
          </CardHeader>
          <CardContent>
            <div className="flex flex-col items-center gap-4">
              {item.description && (
                <p
                  data-test-id={`item-description-${item.id}`}
                  className="theme-muted-text line-clamp-2 text-[11px] leading-snug"
                >
                  {item.description}
                </p>
              )}
              <div className="flex flex-wrap gap-1">
                <ItemCategoryChip category={item.category} />
                {item.tags.map((tag) => (
                  <ItemTagChip key={tag} tag={tag} />
                ))}
                <ItemSizeChip itemSize={item.size} testId={`item-size-${item.id}`} />
                {item.material && <ItemMaterialChip material={item.material} />}
                <ItemWeightChip weight={item.weight} testId={`item-weight-${item.id}`} />
                <ItemDetailChip
                  key={`annual-usage-frequency-${item.id}`}
                  testId={`item-annual-usage-frequency-${item.id}`}
                  label={getAnnualUsageFrequencyLabel(item.annualUsageFrequency)}
                />
              </div>

              <div className="theme-subtle-text flex flex-wrap gap-x-3 gap-y-1 border-t border-slate-50 pt-2 text-[10px] font-medium dark:border-slate-800">
                <span>{formatItemAge(item.purchaseDate)}</span>
                <span
                  data-test-id={`item-price-${item.id}`}
                  className="text-slate-600 dark:text-slate-300"
                >
                  {item.isPresent === true ? (
                    PRESENT_LABEL
                  ) : (
                    <MoneyAmount usd={item.purchasePrice || 0} rate={rate} />
                  )}
                </span>
                {(!item.isPresent || annualUpkeep > 0) && (
                  <span
                    data-test-id={`item-monthly-cost-${item.id}`}
                    className="text-slate-600 dark:text-slate-300"
                  >
                    <MoneyAmount usd={monthlyOwnershipCost} rate={rate} suffix="/mo" />
                  </span>
                )}
                <span
                  data-test-id={`item-cost-per-use-${item.id}`}
                  className="text-slate-600 dark:text-slate-300"
                >
                  <MoneyAmount usd={costPerUse} rate={rate} suffix="/use" />
                </span>
              </div>
            </div>
          </CardContent>
          <CardFooter>
            {/*Status Icons*/}
            <div data-test-id={`status-icons`}>
              {item.isPresent && <PresentBadge testId={`item-present-badge-${item.id}`} />}
              {item.isContainer && <ContainerBadge testId={`item-container-badge-${item.id}`} />}
            </div>
          </CardFooter>
        </Card>
      )}
    </button>
  );
};

export default HomeItemCard;
