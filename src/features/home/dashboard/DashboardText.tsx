import type React from 'react';
import { cn } from '../../../lib/utils';

export const DashboardValue: React.FC<{ children: React.ReactNode; className?: string }> = ({
  children,
  className,
}) => (
  <span
    className={cn('text-[32px] font-black leading-none tracking-tight text-foreground', className)}
  >
    {children}
  </span>
);

export const DashboardLabel: React.FC<{ children: React.ReactNode; className?: string }> = ({
  children,
  className,
}) => (
  <span className={cn('mt-1 text-sm font-medium text-muted-foreground', className)}>
    {children}
  </span>
);

export const DashboardSubValue: React.FC<{ children: React.ReactNode; className?: string }> = ({
  children,
  className,
}) => (
  <span className={cn('text-lg font-semibold leading-none text-muted-foreground', className)}>
    {children}
  </span>
);
