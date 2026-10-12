import type React from 'react';
import { useId } from 'react';
import { Plus, X } from 'lucide-react';
import { cn } from '../../lib/utils';
import { Button } from '../ui/button';
import { Textarea } from '../ui/textarea';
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
  /** What a row is, for the labels: "Note" makes "Note 1", "Remove note 1" and "Add a note". */
  rowLabel: string;
  /**
   * The rows get `${testIdPrefix}-input-${n}` and `${testIdPrefix}-remove-button-${n}`, counted
   * from 1, and the add button `${testIdPrefix}-add-button`.
   */
  testIdPrefix: string;
  disabled?: boolean;
  /**
   * `fields`, a text field for each row, as in a form; `rows`, the texts as the rows of a list
   * between hairlines, edited in place, as the notes about the person in Settings.
   */
  variant?: 'fields' | 'rows';
  /** A line under a row of the list, such as where its text came from. */
  detail?: (row: TRow) => React.ReactNode;
  /** The text of an empty row of the list. */
  placeholder?: string;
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
  variant = 'fields',
  detail,
  placeholder,
}: TextListFieldProps<TRow>) => {
  const listId = useId();
  const rowName = rowLabel.toLowerCase();
  const setText = (key: string, text: string) =>
    onChange(value.map((current) => (current.key === key ? { ...current, text } : current)));
  const removeButton = (row: TRow, index: number) => (
    <Button
      type="button"
      variant="ghost"
      size="icon"
      aria-label={`Remove ${rowName} ${index + 1}`}
      disabled={disabled}
      onClick={() => onChange(value.filter((current) => current.key !== row.key))}
      data-test-id={`${testIdPrefix}-remove-button-${index + 1}`}
      className={cn(variant === 'rows' && 'text-muted-foreground')}
    >
      <X className="size-5" aria-hidden="true" />
    </Button>
  );

  return (
    <div className={cn('flex flex-col', variant === 'rows' ? 'gap-2' : 'gap-3')}>
      {variant === 'fields'
        ? value.map((row, index) => (
            <div key={row.key} className="flex items-start gap-2">
              <div className="min-w-0 flex-1">
                <TextField
                  ariaLabel={`${rowLabel} ${index + 1}`}
                  multiline
                  rows={2}
                  value={row.text}
                  disabled={disabled}
                  onChange={(text) => setText(row.key, text)}
                  testId={`${testIdPrefix}-input-${index + 1}`}
                />
              </div>
              {removeButton(row, index)}
            </div>
          ))
        : value.length > 0 && (
            <ul className="divide-y divide-border border-y border-border">
              {value.map((row, index) => {
                const rowDetail = detail?.(row);
                const detailId = `${listId}-${row.key}`;
                return (
                  <li key={row.key} className="flex items-start gap-2">
                    {/* The padding centres the first line on the remove button. */}
                    <div className="min-w-0 flex-1 py-2.5">
                      <Textarea
                        aria-label={`${rowLabel} ${index + 1}`}
                        aria-describedby={rowDetail ? detailId : undefined}
                        rows={1}
                        value={row.text}
                        placeholder={placeholder}
                        disabled={disabled}
                        onChange={(event) => setText(row.key, event.currentTarget.value)}
                        data-test-id={`${testIdPrefix}-input-${index + 1}`}
                        className="field-sizing-content rounded-lg bg-transparent p-0"
                      />
                      {rowDetail && (
                        <p id={detailId} className="text-sm text-muted-foreground">
                          {rowDetail}
                        </p>
                      )}
                    </div>
                    {removeButton(row, index)}
                  </li>
                );
              })}
            </ul>
          )}
      {/* Under a list, the icon lines up with the rows' text, and the padding hangs outside. */}
      <Button
        type="button"
        variant="ghost"
        className={cn('self-start', variant === 'rows' && '-ml-5')}
        disabled={disabled || value.length >= max}
        onClick={() => onChange([...value, newRow()])}
        data-test-id={`${testIdPrefix}-add-button`}
      >
        <Plus className="size-5" aria-hidden="true" />
        Add a {rowName}
      </Button>
    </div>
  );
};
