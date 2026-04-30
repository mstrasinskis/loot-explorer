import React from 'react'
import type { Item } from '../../../db'
import { createMonthlyCostById } from '../itemList/homeItemListUtils'
import { normalizeAnnualUpkeep } from '../../../utils/itemCostUtils'
import { DashboardLabel } from './DashboardText'

function formatMoney(value: number): string {
  return `$${value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

type Row = {
  label: string
  primary: string
  secondary?: string
}

type ItemFinancialsCardProps = {
  items: Item[]
}

const ItemFinancialsCard: React.FC<ItemFinancialsCardProps> = ({ items }) => {
  const rows = React.useMemo((): Row[] => {
    if (items.length === 0) return []

    const monthlyCostById = createMonthlyCostById(items)

    const totalPrice = items.reduce((s, item) => s + (item.purchasePrice ?? 0), 0)
    const avgPrice = totalPrice / items.length

    const totalMonthly = Array.from(monthlyCostById.values()).reduce((s, v) => s + v, 0)
    const avgMonthly = totalMonthly / items.length

    const totalAnnualUpkeep = items.reduce((s, item) => s + normalizeAnnualUpkeep(item.annualUpkeep), 0)

    return [
      { label: 'Total Price', primary: formatMoney(totalPrice), secondary: `avg ${formatMoney(avgPrice)}` },
      { label: 'Monthly Ownership', primary: `${formatMoney(totalMonthly)}/mo`, secondary: `avg ${formatMoney(avgMonthly)}/mo` },
      { label: 'Annual Upkeep', primary: `${formatMoney(totalAnnualUpkeep)}/yr` },
    ]
  }, [items])

  return (
    <div className="w-[260px] rounded-2xl border border-border bg-card p-4 shadow-sm">
      <DashboardLabel className="mt-0 mb-3 block text-center">Financials</DashboardLabel>
      <div className="flex flex-col gap-3">
        {rows.map((row, i) => (
          <React.Fragment key={row.label}>
            {i > 0 && <div className="border-t border-border" />}
            <div className="flex flex-col gap-0.5">
              <span className="text-xs font-medium text-muted-foreground">{row.label}</span>
              <span className="text-lg font-bold leading-tight text-foreground">{row.primary}</span>
              {row.secondary && (
                <span className="text-xs text-muted-foreground">{row.secondary}</span>
              )}
            </div>
          </React.Fragment>
        ))}
      </div>
    </div>
  )
}

export default ItemFinancialsCard
