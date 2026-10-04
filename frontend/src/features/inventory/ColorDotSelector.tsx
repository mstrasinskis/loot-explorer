import type React from 'react';
import { ITEM_COLORS, toColorTestIdPart, type ItemColor } from '../../item/itemColor';
import ColorSwatch from './ColorSwatch';
import { ColorSelectField } from '../../components/fields/ColorSelectField';

interface ColorDotSelectorProps {
  label?: React.ReactNode;
  value: ItemColor;
  onChange: (color: ItemColor) => void;
  testIdPrefix: string;
}

const ColorDotSelector: React.FC<ColorDotSelectorProps> = ({
  label,
  value,
  onChange,
  testIdPrefix,
}) => (
  <ColorSelectField
    label={label}
    value={value}
    onChange={onChange}
    options={ITEM_COLORS}
    getOptionTestIdPart={toColorTestIdPart}
    testIdPrefix={testIdPrefix}
    renderOption={(color) => <ColorSwatch color={color} className="h-6 w-6" />}
  />
);

export default ColorDotSelector;
