import React from 'react'
import { ITEM_COLORS, normalizeItemColor, toColorTestIdPart, type ItemColor } from '../../itemColor'
import ColorSwatch from './ColorSwatch'
import { ColorSelectField } from '../fields/ColorSelectField'

interface ColorDotSelectorProps {
  label?: string
  value: ItemColor
  onChange: (color: ItemColor) => void
  testIdPrefix: string
}

const ColorDotSelector: React.FC<ColorDotSelectorProps> = ({
  label,
  value,
  onChange,
  testIdPrefix,
}) => {
  const selectedColor = normalizeItemColor(value)

  return (
    <ColorSelectField
      label={label}
      labelClassName="theme-subtle-text block text-xs font-black uppercase tracking-widest"
      className="space-y-2"
      value={selectedColor}
      onChange={onChange}
      options={ITEM_COLORS}
      getOptionTestIdPart={toColorTestIdPart}
      testIdPrefix={testIdPrefix}
      optionClassName="cursor-pointer"
      selectedOptionClassName="inline-flex rounded-full border border-transparent p-0.5 transition-all peer-focus-visible:ring-2 peer-focus-visible:ring-blue-300 peer-checked:border-blue-500 peer-checked:ring-2 peer-checked:ring-blue-200 dark:peer-checked:ring-blue-900"
      unselectedOptionClassName="inline-flex rounded-full border border-transparent p-0.5 transition-all peer-focus-visible:ring-2 peer-focus-visible:ring-blue-300 peer-checked:border-blue-500 peer-checked:ring-2 peer-checked:ring-blue-200 dark:peer-checked:ring-blue-900"
      renderOption={(color) => <ColorSwatch color={color} className="h-6 w-6" />}
    />
  )
}

export default ColorDotSelector
