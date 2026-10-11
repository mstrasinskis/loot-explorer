import { PlusIcon, XMarkIcon } from '@heroicons/react/24/outline';
import { Button } from '../ui/button';
import { TextField } from './TextField';

/** A row of the list: its React key, which stays while the rows before it go, and its text. */
export type TextRow = { key: string; text: string };

export type TextListFieldProps<TRow extends TextRow> = {
  value: TRow[];
  onChange: (value: TRow[]) => void;
  /** An empty row, for the add button. */
  newRow: () => TRow;
  /** The add button is disabled at this many rows. */
  max: number;
  /** What a row is, for the labels: "Note" makes "Note 1", "Remove note 1" and "Add note". */
  rowLabel: string;
  /**
   * The rows get `${testIdPrefix}-input-${n}` and `${testIdPrefix}-remove-button-${n}`, counted
   * from 1, and the add button `${testIdPrefix}-add-button`.
   */
  testIdPrefix: string;
  disabled?: boolean;
};

/** A list of texts: a multiline input with a remove button each, and an add button up to `max`. */
export const TextListField = <TRow extends TextRow>({
  value,
  onChange,
  newRow,
  max,
  rowLabel,
  testIdPrefix,
  disabled,
}: TextListFieldProps<TRow>) => {
  const rowName = rowLabel.toLowerCase();
  return (
    <div className="flex flex-col gap-3">
      {value.map((row, index) => (
        <div key={row.key} className="flex items-start gap-2">
          <div className="min-w-0 flex-1">
            <TextField
              ariaLabel={`${rowLabel} ${index + 1}`}
              multiline
              rows={2}
              value={row.text}
              disabled={disabled}
              onChange={(text) =>
                onChange(
                  value.map((current) =>
                    current.key === row.key ? { ...current, text } : current,
                  ),
                )
              }
              testId={`${testIdPrefix}-input-${index + 1}`}
            />
          </div>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label={`Remove ${rowName} ${index + 1}`}
            disabled={disabled}
            onClick={() => onChange(value.filter((current) => current.key !== row.key))}
            data-test-id={`${testIdPrefix}-remove-button-${index + 1}`}
          >
            <XMarkIcon className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>
      ))}
      <Button
        type="button"
        variant="outline"
        size="sm"
        className="self-start"
        disabled={disabled || value.length >= max}
        onClick={() => onChange([...value, newRow()])}
        data-test-id={`${testIdPrefix}-add-button`}
      >
        <PlusIcon className="h-3.5 w-3.5" aria-hidden="true" />
        Add {rowName}
      </Button>
    </div>
  );
};
