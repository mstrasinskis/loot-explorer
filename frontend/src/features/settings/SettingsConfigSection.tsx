import type React from 'react';
import { useUserStore } from '../../store';
import { MoneyNumberField } from '../../components/fields/MoneyNumberField';
import MoneyIcon from '../../components/MoneyIcon';

const RATE_LABEL = (
  <span className="inline-flex items-center gap-1">
    Conversion Rate USD → <MoneyIcon />
  </span>
);

const SettingsConfigSection: React.FC = () => {
  const { moneyConversionRate, setMoneyConversionRate } = useUserStore();

  return (
    <div data-test-id="settings-form">
      <MoneyNumberField
        label={RATE_LABEL}
        value={moneyConversionRate}
        onChange={(v) => setMoneyConversionRate(v ?? 1)}
        min={0.0001}
        step={0.01}
        testId="settings-money-conversion-rate"
      />
    </div>
  );
};

export default SettingsConfigSection;
