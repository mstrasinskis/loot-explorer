import React from 'react'
import * as SliderPrimitive from '@radix-ui/react-slider'

import { cn } from '../../utils/cn'

export const Slider = React.forwardRef<
  React.ElementRef<typeof SliderPrimitive.Root>,
  React.ComponentPropsWithoutRef<typeof SliderPrimitive.Root>
>(({ className, defaultValue, value, min = 0, max = 100, ...props }, ref) => (
  <SliderPrimitive.Root
    ref={ref}
    data-slot="slider"
    defaultValue={defaultValue}
    value={value}
    min={min}
    max={max}
    className={cn('relative flex w-full touch-none items-center select-none data-[disabled]:opacity-50', className)}
    {...props}
  >
    <SliderPrimitive.Track data-slot="slider-track" className="bg-muted relative h-2 w-full grow overflow-hidden rounded-full">
      <SliderPrimitive.Range data-slot="slider-range" className="bg-primary absolute h-full" />
    </SliderPrimitive.Track>
    {(value ?? defaultValue ?? [min]).map((_, index) => (
      <SliderPrimitive.Thumb
        key={index}
        data-slot="slider-thumb"
        className="border-primary bg-background ring-ring/50 block size-4 shrink-0 rounded-full border shadow-sm transition-[color,box-shadow] hover:ring-4 focus-visible:ring-4 focus-visible:outline-none disabled:pointer-events-none disabled:opacity-50"
      />
    ))}
  </SliderPrimitive.Root>
))
Slider.displayName = SliderPrimitive.Root.displayName
