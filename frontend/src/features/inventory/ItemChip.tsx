import type React from 'react';
import { Badge } from '../../components/ui/badge';

/** The chip's size: the capture card's, the item dialog's, and its title's. */
export type ChipSize = 'default' | 'lg' | 'xl';

type ChipVariant = 'secondary' | 'outline';

// The secondary chips, the category and the tags, are lighter than the outline chips of the
// physical fields, so each variant has its own sizes.
const CHIP_CLASS: Record<ChipVariant, Record<ChipSize, string>> = {
  secondary: {
    default: 'gap-1',
    lg: 'h-auto gap-1.5 px-3 py-1 text-xs',
    xl: 'h-auto gap-1.5 px-3.5 py-1.5 text-sm',
  },
  outline: {
    default: 'max-w-full gap-1 px-2 py-1 text-[10px] font-semibold',
    lg: 'h-auto max-w-full gap-1.5 px-2.5 py-1.5 text-xs font-semibold',
    xl: 'h-auto max-w-full gap-2 px-3 py-2 text-sm font-semibold',
  },
};

const ICON_SLOT_CLASS: Record<ChipSize, string> = {
  default: 'size-3',
  lg: 'size-3.5',
  xl: 'size-4',
};

type ItemChipProps = {
  variant: ChipVariant;
  size?: ChipSize;
  /** A Lucide icon or the color swatch, which the chip sizes. */
  icon?: React.ReactNode;
  testId?: string;
  children: React.ReactNode;
};

/** A badge for one of an item's fields. */
const ItemChip: React.FC<ItemChipProps> = ({
  variant,
  size = 'default',
  icon,
  testId,
  children,
}) => (
  <Badge variant={variant} data-test-id={testId} className={CHIP_CLASS[variant][size]}>
    {icon !== undefined && (
      <span
        className={`${ICON_SLOT_CLASS[size]} block shrink-0 [&>*]:size-full`}
        aria-hidden="true"
      >
        {icon}
      </span>
    )}
    {children}
  </Badge>
);

export default ItemChip;
