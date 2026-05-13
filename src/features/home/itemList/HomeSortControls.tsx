import type React from 'react';
import { SelectField } from '../../../components/fields/SelectField';
import { Button } from '../../../components/ui/button';
import type { SortCriterion, SortDirection } from './homeItemListUtils';

type HomeSortControlsProps = {
  sortCriterion: SortCriterion;
  sortDirection: SortDirection;
  onSortCriterionChange: (value: SortCriterion) => void;
  onSortDirectionChange: (value: SortDirection) => void;
};

const HomeSortControls: React.FC<HomeSortControlsProps> = ({
  sortCriterion,
  sortDirection,
  onSortCriterionChange,
  onSortDirectionChange,
}) => {
  return (
    <div className="flex items-center gap-2">
      <div className="w-44">
        <SelectField
          id="home-sort-select"
          ariaLabel="Sort items"
          testId="home-sort-select"
          value={sortCriterion}
          onChange={onSortCriterionChange}
          options={[
            { value: 'purchaseDate', label: 'Purchase Date' },
            { value: 'price', label: 'Price' },
            { value: 'monthlyOwnershipCost', label: 'Monthly Ownership Cost' },
            { value: 'costPerUse', label: 'Cost Per Use' },
            { value: 'weight', label: 'Weight' },
          ]}
        />
      </div>

      <Button
        type="button"
        variant="outline"
        size="icon"
        data-test-id="home-sort-direction-toggle"
        data-sort-direction={sortDirection}
        aria-label={`Sort direction: ${sortDirection === 'asc' ? 'ascending' : 'descending'}`}
        onClick={() => onSortDirectionChange(sortDirection === 'asc' ? 'desc' : 'asc')}
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
          className="h-4 w-4"
        >
          {sortDirection === 'asc' ? (
            <path d="m12 5-5 5m5-5 5 5M12 5v14" />
          ) : (
            <path d="m12 19-5-5m5 5 5-5M12 19V5" />
          )}
        </svg>
      </Button>
    </div>
  );
};

export default HomeSortControls;
