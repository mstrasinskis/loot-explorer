import type React from "react";
import { PauseIcon } from "@heroicons/react/24/solid";
import { getAnnualUsageFrequencyLabel } from "../../../annualUsageFrequency";
import type { Item } from "../../../db";
import { getItemSizeDisplayName } from "../../../itemSize";
import { formatItemPurchasePrice } from "../../../itemPresent";
import ColorSwatch from "../../item/ColorSwatch";
import ItemDetailChip from "../../item/ItemDetailChip";
import ItemTagChip from "../../item/ItemTagChip";
import PresentBadge from "../../item/PresentBadge";
import ContainerBadge from "../../item/ContainerBadge";
import { formatHomePurchaseDate } from "./homeItemListUtils";
import { normalizeAnnualUpkeep } from "../../../utils/itemCostUtils";
import { isUsagePaused } from "../../../usageHistory";
import { Card, CardContent, CardFooter, CardHeader } from "../../ui/card";
import {
  Avatar,
  AvatarBadge,
  AvatarFallback,
  AvatarImage,
} from "../../ui/avatar";

type HomeItemCardProps = {
  item: Item;
  itemPhoto?: string;
  isCompactHomeView: boolean;
  realMonthlyCost: number;
  costPerUse: number;
  onOpen: (id: string) => void;
  onToggleUsagePaused: (id: string) => void;
  onDelete: (id: string) => void;
};

const HomeItemCard: React.FC<HomeItemCardProps> = ({
  item,
  itemPhoto,
  isCompactHomeView,
  realMonthlyCost,
  costPerUse,
  onOpen,
}) => {
  const annualUpkeep = normalizeAnnualUpkeep(item.annualUpkeep);
  const isPaused = isUsagePaused(item.usageHistory);
  const detailChips = [
    {
      key: `size-${item.id}`,
      label: item.size ? getItemSizeDisplayName(item.size) : "N/A",
      testId: `item-size-${item.id}`,
    },
    { key: `material-${item.id}`, label: item.material || "N/A" },
    {
      key: `weight-${item.id}`,
      label: item.weight ? `${item.weight} kg` : "N/A",
      testId: `item-weight-${item.id}`,
    },
    {
      key: `annual-usage-frequency-${item.id}`,
      label: getAnnualUsageFrequencyLabel(item.annualUsageFrequency),
      testId: `item-annual-usage-frequency-${item.id}`,
    },
  ];

  return (
    <div onClick={() => onOpen(item.id)} data-test-id={`item-card-${item.id}`}>
      {isCompactHomeView && (
        <>
          <Avatar size="lg">
            <AvatarImage src={itemPhoto} alt={item.name} />
            <AvatarFallback>{item.name}</AvatarFallback>
            {(isPaused || item.isPresent || item.isContainer) && (
              <AvatarBadge>
                {isPaused && <PauseIcon aria-hidden="true" />}
                {item.isPresent && (
                  <PresentBadge testId={`item-present-badge-${item.id}`} />
                )}
                {item.isContainer && (
                  <ContainerBadge testId={`item-container-badge-${item.id}`} />
                )}
              </AvatarBadge>
            )}
          </Avatar>
        </>
      )}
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
                {item.tags.map((tag) => (
                  <ItemTagChip key={tag} tag={tag} />
                ))}
                {detailChips.map((chip) => (
                  <ItemDetailChip
                    key={chip.key}
                    testId={chip.testId}
                    label={chip.label}
                  />
                ))}
              </div>

              <div className="theme-subtle-text flex flex-wrap gap-x-3 gap-y-1 border-t border-slate-50 pt-2 text-[10px] font-medium dark:border-slate-800">
                <span>{formatHomePurchaseDate(item.purchaseDate)}</span>
                <span
                  data-test-id={`item-price-${item.id}`}
                  className="text-slate-600 dark:text-slate-300"
                >
                  {formatItemPurchasePrice(
                    item.purchasePrice || 0,
                    item.isPresent === true,
                  )}
                </span>
                {(!item.isPresent || annualUpkeep > 0) && (
                  <span
                    data-test-id={`item-monthly-cost-${item.id}`}
                    className="text-slate-600 dark:text-slate-300"
                  >
                    ${realMonthlyCost.toFixed(2)}/mo
                  </span>
                )}
                <span
                  data-test-id={`item-cost-per-use-${item.id}`}
                  className="text-slate-600 dark:text-slate-300"
                >
                  ${costPerUse.toFixed(2)}/use
                </span>
              </div>
            </div>
          </CardContent>
          <CardFooter>
            {/*Status Icons*/}
            <div data-test-id={`status-icons`}>
              {isPaused && <PauseIcon aria-hidden="true" />}
              {item.isPresent && (
                <PresentBadge testId={`item-present-badge-${item.id}`} />
              )}
              {item.isContainer && (
                <ContainerBadge testId={`item-container-badge-${item.id}`} />
              )}
            </div>
          </CardFooter>
        </Card>
      )}
    </div>
  );
};

export default HomeItemCard;
