import type React from "react";
import { getAnnualUsageFrequencyLabel } from "../../../annualUsageFrequency";
import type { Item } from "../../../db";
import { formatItemPurchasePrice } from "../../../itemPresent";
import { getItemSizeDisplayName } from "../../../itemSize";
import { normalizeAnnualUpkeep } from "../../../utils/itemCostUtils";
import ItemAvatar from "../../item/ItemAvatar";
import ItemTagChip from "../../item/ItemTagChip";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../../ui/table";
import { formatItemAge } from "./homeItemListUtils";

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
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead className="w-12" />
          <TableHead>Name</TableHead>
          <TableHead>Description</TableHead>
          <TableHead>Tags</TableHead>
          <TableHead>Usage Frequency</TableHead>
          <TableHead>Age</TableHead>
          <TableHead>Price</TableHead>
          <TableHead>Cost / Use</TableHead>
          <TableHead>Size</TableHead>
          <TableHead>Weight</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((item) => {
          const annualUpkeep = normalizeAnnualUpkeep(item.annualUpkeep);
          const priceLabel = formatItemPurchasePrice(
            item.purchasePrice || 0,
            item.isPresent === true,
          );
          const upkeepLabel = annualUpkeep > 0 ? `(upkeep $${annualUpkeep.toFixed(0)})` : null;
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
              <TableCell className="max-w-48 text-muted-foreground">
                <span className="line-clamp-2 text-xs">{item.description}</span>
              </TableCell>
              <TableCell>
                <div className="flex flex-wrap gap-1">
                  {item.tags.map((tag) => (
                    <ItemTagChip key={tag} tag={tag} />
                  ))}
                </div>
              </TableCell>
              <TableCell className="whitespace-nowrap text-xs">
                {getAnnualUsageFrequencyLabel(item.annualUsageFrequency)}
              </TableCell>
              <TableCell className="whitespace-nowrap text-xs">
                {formatItemAge(item.purchaseDate)}
              </TableCell>
              <TableCell className="whitespace-nowrap text-xs">
                <span>{priceLabel}</span>
                {upkeepLabel && <><br /><span className="text-muted-foreground">{upkeepLabel}</span></>}
              </TableCell>
              <TableCell className="whitespace-nowrap text-xs">
                ${costPerUse.toFixed(2)}
              </TableCell>
              <TableCell className="text-xs">
                {getItemSizeDisplayName(item.size)}
              </TableCell>
              <TableCell className="whitespace-nowrap text-xs">
                {item.weight != null ? `${item.weight} kg` : "—"}
              </TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
};

export default HomeItemTable;
