import type React from 'react';
import { formatUsdAsMoney } from '../utils/moneyUtils';

export type MoneyAmountProps = {
  usd: number;
  rate: number;
  suffix?: string;
  className?: string;
};

export const MoneyAmount: React.FC<MoneyAmountProps> = ({ usd, rate, suffix, className }) => (
  <span className={className}>
    {formatUsdAsMoney(usd, rate)}
    {suffix}
  </span>
);
