import type React from 'react'
import { SelectField } from '../../fields/SelectField'
import { Button } from '../../ui/button'
import type { SortCriterion, SortDirection } from './homeItemListUtils'

type HomeSortControlsProps = {
  sortCriterion: SortCriterion
  sortDirection: SortDirection
  onSortCriterionChange: (value: SortCriterion) => void
  onSortDirectionChange: (value: SortDirection) => void
}

const HomeSortControls: React.FC<HomeSortControlsProps> = ({
  sortCriterion,
  sortDirection,
  onSortCriterionChange,
  onSortDirectionChange,
}) => {
  return (
    <div className="flex items-center gap-2">
      <SelectField
        id="home-sort-select"
        label="Sort items"
        labelClassName="sr-only"
        testId="home-sort-select"
        value={sortCriterion}
        onChange={onSortCriterionChange}
        options={[
          { value: 'purchaseDate', label: 'Purchase Date' },
          { value: 'price', label: 'Price' },
          { value: 'realMonthlyPrice', label: 'Real Monthly Price' },
          { value: 'costPerUse', label: 'Cost Per Use' },
          { value: 'weight', label: 'Weight' },
        ]}
        controlClassName="h-9 rounded-lg border border-slate-200 bg-white px-3 text-sm font-medium text-slate-600 focus:outline-none focus:ring-2 focus:ring-blue-200 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:focus:ring-blue-950"
      />

      <Button
        type="button"
        variant="outline"
        data-test-id="home-sort-direction-toggle"
        data-sort-direction={sortDirection}
        aria-label={`Sort direction: ${sortDirection === 'asc' ? 'ascending' : 'descending'}`}
        onClick={() => onSortDirectionChange(sortDirection === 'asc' ? 'desc' : 'asc')}
        className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 text-slate-600 transition-colors hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="h-4 w-4"
        >
          {sortDirection === 'asc' ? <path d="m12 5-5 5m5-5 5 5M12 5v14" /> : <path d="m12 19-5-5m5 5 5-5M12 19V5" />}
        </svg>
      </Button>
    </div>
  )
}

export default HomeSortControls
