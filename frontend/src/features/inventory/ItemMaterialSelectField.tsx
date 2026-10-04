import type React from 'react';
import { FieldShell } from '../../components/fields/FieldShell';
import { getDescribedBy } from '../../components/fields/fieldShared';
import type { FieldBaseProps } from '../../components/fields/types';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../../components/ui/select';
import { ITEM_MATERIAL_LABELS, ITEM_MATERIALS, type ItemMaterial } from '../../item/itemMaterial';
import ItemMaterialIcon from './ItemMaterialIcon';

type ItemMaterialSelectFieldProps = FieldBaseProps & {
  value: ItemMaterial;
  onChange: (value: ItemMaterial) => void;
};

const ItemMaterialSelectField: React.FC<ItemMaterialSelectFieldProps> = ({
  value,
  onChange,
  disabled,
  readOnly,
  required,
  autoFocus,
  onBlur,
  testId,
  invalid,
  ...baseProps
}) => {
  return (
    <FieldShell {...baseProps} invalid={invalid}>
      {({ id, descriptionId, errorId }) => (
        <Select
          value={value}
          disabled={disabled || readOnly}
          required={required}
          onValueChange={(v) => onChange(v as ItemMaterial)}
        >
          <SelectTrigger
            id={id}
            autoFocus={autoFocus}
            aria-invalid={invalid || undefined}
            aria-describedby={getDescribedBy(descriptionId, errorId)}
            data-test-id={testId}
            data-selected-value={value}
            onBlur={onBlur}
          >
            <SelectValue placeholder="Select material…" />
          </SelectTrigger>
          <SelectContent>
            {ITEM_MATERIALS.map((material) => (
              <SelectItem key={material} value={material}>
                <span className="flex items-center gap-2">
                  <ItemMaterialIcon
                    material={material}
                    className="size-4 shrink-0 text-muted-foreground"
                    aria-hidden="true"
                  />
                  {ITEM_MATERIAL_LABELS[material]}
                </span>
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}
    </FieldShell>
  );
};

export default ItemMaterialSelectField;
