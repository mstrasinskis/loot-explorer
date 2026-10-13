import type * as React from 'react';
import { Switch as SwitchPrimitive } from 'radix-ui';

import { cn } from '@/lib/utils';

// On, a filled track with a light knob; off, an outlined track with a filled knob. The `after`
// layer makes the 44 px target.
function Switch({ className, ...props }: React.ComponentProps<typeof SwitchPrimitive.Root>) {
  return (
    <SwitchPrimitive.Root
      data-slot="switch"
      className={cn(
        'peer group/switch relative inline-flex h-5 w-9 shrink-0 items-center rounded-full border-2 border-primary transition-colors duration-150 after:absolute after:-inset-3 data-checked:bg-primary data-disabled:cursor-not-allowed data-disabled:opacity-50',
        className,
      )}
      {...props}
    >
      <SwitchPrimitive.Thumb
        data-slot="switch-thumb"
        className="pointer-events-none block size-3 rounded-full motion-safe:transition-transform motion-safe:duration-150 data-checked:translate-x-4.5 data-checked:bg-primary-foreground data-unchecked:translate-x-0.5 data-unchecked:bg-primary"
      />
    </SwitchPrimitive.Root>
  );
}

export { Switch };
