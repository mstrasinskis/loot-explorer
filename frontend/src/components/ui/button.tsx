import type * as React from 'react';
import { cva, type VariantProps } from 'class-variance-authority';
import { Slot } from 'radix-ui';

import { cn } from '@/lib/utils';

// The roles and sizes of docs/style-guide.md#buttons. `default` is the primary role, and
// `on-muted` is the secondary action on a `bg-muted` or `bg-card` surface.
const buttonVariants = cva(
  "group/button inline-flex shrink-0 items-center justify-center gap-2 rounded-full text-base font-medium whitespace-nowrap transition duration-150 select-none disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-5",
  {
    variants: {
      variant: {
        default: 'bg-primary text-primary-foreground hover:brightness-95',
        heather: 'bg-heather text-heather-foreground hover:brightness-95',
        outline: 'border border-input bg-background hover:bg-accent aria-expanded:bg-accent',
        secondary: 'bg-secondary text-secondary-foreground hover:bg-accent aria-expanded:bg-accent',
        'on-muted': 'bg-background hover:bg-accent aria-expanded:bg-accent',
        ghost: 'hover:bg-accent aria-expanded:bg-accent',
        destructive: 'border border-input bg-background text-destructive hover:bg-accent',
        'destructive-filled': 'bg-destructive text-destructive-foreground hover:brightness-95',
        link: 'underline underline-offset-4 hover:text-muted-foreground',
      },
      size: {
        default: 'h-11 px-5',
        lg: 'h-12 px-6',
        // Compact on the desktop only: on the phone a button keeps its 44 px target.
        sm: 'h-11 px-5 lg:h-9 lg:px-4',
        icon: 'size-11',
      },
    },
    defaultVariants: {
      variant: 'default',
      size: 'default',
    },
  },
);

function Button({
  className,
  variant = 'default',
  size = 'default',
  asChild = false,
  ...props
}: React.ComponentProps<'button'> &
  VariantProps<typeof buttonVariants> & {
    asChild?: boolean;
  }) {
  const Comp = asChild ? Slot.Root : 'button';

  return (
    <Comp
      data-slot="button"
      data-variant={variant}
      data-size={size}
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  );
}

export { Button };
