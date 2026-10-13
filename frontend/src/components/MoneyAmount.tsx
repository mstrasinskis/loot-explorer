import type React from 'react';
import { formatUsd } from '../utils/moneyUtils';

export type MoneyAmountProps = {
  usd: number;
  suffix?: string;
  className?: string;
};

export const MoneyAmount: React.FC<MoneyAmountProps> = ({ usd, suffix, className }) => (
  <span className={className}>
    {formatUsd(usd)}
    {suffix}
  </span>
);
