import type React from 'react';
import { XIcon } from 'lucide-react';
import { TextField } from '../../../components/fields/TextField';
import { Button } from '../../../components/ui/button';

type HomeSearchBarProps = {
  value: string;
  onChange: (value: string) => void;
  onClear: () => void;
};

const HomeSearchBar: React.FC<HomeSearchBarProps> = ({ value, onChange, onClear }) => {
  return (
    <div className="min-w-0 flex-1">
      <TextField
        id="home-search-input"
        type="search"
        value={value}
        onChange={onChange}
        ariaLabel="Search items"
        testId="home-search-input"
        placeholder="Search by name, description, color, material, size..."
      />
      {value !== '' && (
        <div className="mt-2">
          <Button
            type="button"
            data-test-id="home-search-clear"
            onClick={onClear}
            aria-label="Clear search"
            variant="ghost"
            size="icon"
          >
            <XIcon className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>
      )}
    </div>
  );
};

export default HomeSearchBar;
