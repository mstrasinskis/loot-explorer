import type React from 'react';
import { getItemColorSwatchStyle, type ItemColor } from '../../item/itemColor';

interface ColorSwatchProps {
  color: ItemColor;
  className?: string;
  testId?: string;
}

const ColorSwatch: React.FC<ColorSwatchProps> = ({ color, className = 'h-4 w-4', testId }) => (
  <span
    data-test-id={testId}
    title={color}
    className={`color-swatch inline-block rounded-full border ${className}`}
    style={getItemColorSwatchStyle(color)}
  >
    <span className="sr-only">{color}</span>
  </span>
);

export default ColorSwatch;
