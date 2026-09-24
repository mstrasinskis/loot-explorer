import type React from 'react';
import { Badge } from '../../components/ui/badge';

type ChipSize = 'default' | 'lg' | 'xl';

const sizeClass: Record<ChipSize, string> = {
  default: '',
  lg: 'h-auto px-3 py-1 text-xs',
  xl: 'h-auto px-3.5 py-1.5 text-sm',
};

type ItemTagChipProps = {
  tag: string;
  size?: ChipSize;
};

const ItemTagChip: React.FC<ItemTagChipProps> = ({ tag, size = 'default' }) => (
  <Badge variant="secondary" className={sizeClass[size]}>
    {tag}
  </Badge>
);

export default ItemTagChip;
