import type React from 'react';
import { Badge } from '../../components/ui/badge';

type ItemDetailChipProps = {
  label: string;
  testId?: string;
};

const ItemDetailChip: React.FC<ItemDetailChipProps> = ({ label, testId }) => (
  <Badge
    variant="outline"
    data-test-id={testId}
    className="max-w-full px-2 py-1 text-[10px] font-semibold"
  >
    {label}
  </Badge>
);

export default ItemDetailChip;
