import type React from 'react'
import { WeightTilde } from 'lucide-react'
import { Badge } from '../ui/badge'

type ItemWeightChipProps = {
  weight?: number
  testId?: string
}

const ItemWeightChip: React.FC<ItemWeightChipProps> = ({ weight, testId }) => (
  <Badge variant="outline" data-test-id={testId} className="max-w-full gap-1 px-2 py-1 text-[10px] font-semibold">
    <WeightTilde className="size-3 shrink-0" aria-hidden="true" />
    {weight != null ? `${weight} kg` : 'N/A'}
  </Badge>
)

export default ItemWeightChip
