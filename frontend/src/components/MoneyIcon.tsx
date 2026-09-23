import type React from 'react';
import { Coins } from 'lucide-react';
import { cn } from '@/lib/utils';
import { formatUsdAsMoney } from '../utils/moneyUtils';

type MoneyIconProps = { className?: string };

const MoneyIcon: React.FC<MoneyIconProps> = ({ className }) => (
  <Coins className={cn('h-4 w-4 shrink-0', className)} aria-hidden="true" />
);

export type MoneyAmountProps = {
  usd: number;
  rate: number;
  suffix?: string;
  className?: string;
};

export const MoneyAmount: React.FC<MoneyAmountProps> = ({ usd, rate, suffix, className }) => (
  <span className={cn('inline-flex items-center gap-0.5', className)}>
    <MoneyIcon />
    {formatUsdAsMoney(usd, rate)}
    {suffix}
  </span>
);

export default MoneyIcon;
