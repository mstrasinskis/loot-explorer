import React from 'react'
import { WeightTilde, WashingMachine } from 'lucide-react'
import { AspectRatio } from '../../ui/aspect-ratio'
import { DashboardValue, DashboardLabel, DashboardSubValue } from './DashboardText'

const WASHING_MACHINE_KG = 70

function formatWeight(kg: number): string {
  if (kg >= 500) {
    return `${(kg / 1000).toLocaleString(undefined, { maximumFractionDigits: 1 })}t`
  }
  return `${kg.toLocaleString(undefined, { maximumFractionDigits: 1 })}kg`
}

type ItemWeightCardProps = {
  totalWeightKg: number
}

const ItemWeightCard: React.FC<ItemWeightCardProps> = ({ totalWeightKg }) => {
  const washingMachines = totalWeightKg / WASHING_MACHINE_KG

  return (
    <div className="w-full max-w-[200px]">
      <AspectRatio ratio={1}>
        <div className="flex h-full w-full flex-col items-center justify-center rounded-2xl border border-border bg-card p-4 shadow-sm">
          <WeightTilde className="mb-1 size-4 text-muted-foreground" aria-hidden="true" />
          <DashboardValue>{formatWeight(totalWeightKg)}</DashboardValue>
          <DashboardLabel className="mt-2 flex items-center gap-1">
            <WashingMachine className="size-3.5 shrink-0" aria-hidden="true" />
            <DashboardSubValue>{washingMachines.toLocaleString(undefined, { maximumFractionDigits: 1 })}</DashboardSubValue>
          </DashboardLabel>
        </div>
      </AspectRatio>
    </div>
  )
}

export default ItemWeightCard
