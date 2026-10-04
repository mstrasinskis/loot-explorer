import type React from 'react';
import { getItemColorSwatchDisplayStyle, normalizeItemColor } from '../../item/itemColor';

interface ColorSwatchProps {
  color: unknown;
  className?: string;
  testId?: string;
}

const ColorSwatch: React.FC<ColorSwatchProps> = ({ color, className = 'h-4 w-4', testId }) => {
  const normalizedColor = normalizeItemColor(color);
  const swatchStyle = getItemColorSwatchDisplayStyle(normalizedColor);

  return (
    <span
      data-test-id={testId}
      title={normalizedColor}
      className={`color-swatch inline-block rounded-full border ${className}`}
      style={swatchStyle}
    >
      <span className="sr-only">{normalizedColor}</span>
    </span>
  );
};

export default ColorSwatch;
