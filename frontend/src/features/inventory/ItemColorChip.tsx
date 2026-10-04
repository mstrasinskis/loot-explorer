import type React from 'react';
import { Badge } from '../../components/ui/badge';
import { getItemColorSwatchDisplayStyle, normalizeItemColor } from '../../item/itemColor';

type ChipSize = 'default' | 'lg' | 'xl';

const chipSizeClass: Record<ChipSize, string> = {
  default: 'max-w-full gap-1 px-2 py-1 text-[10px] font-semibold',
  lg: 'h-auto max-w-full gap-1.5 px-2.5 py-1.5 text-xs font-semibold',
  xl: 'h-auto max-w-full gap-2 px-3 py-2 text-sm font-semibold',
};

const swatchSizeClass: Record<ChipSize, string> = {
  default: 'size-3 shrink-0 rounded-full border inline-block',
  lg: 'size-3.5 shrink-0 rounded-full border inline-block',
  xl: 'size-4 shrink-0 rounded-full border inline-block',
};

type ItemColorChipProps = {
  color?: string;
  size?: ChipSize;
  testId?: string;
};

const ItemColorChip: React.FC<ItemColorChipProps> = ({ color, size = 'default', testId }) => {
  const normalizedColor = normalizeItemColor(color);
  const swatchStyle = getItemColorSwatchDisplayStyle(normalizedColor);

  return (
    <Badge variant="outline" data-test-id={testId} className={chipSizeClass[size]}>
      <span className={swatchSizeClass[size]} style={swatchStyle} aria-hidden="true" />
      <span className="capitalize">{normalizedColor || 'N/A'}</span>
    </Badge>
  );
};

export default ItemColorChip;
