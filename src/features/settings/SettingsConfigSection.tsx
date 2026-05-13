import type React from 'react';
import { useUserStore } from '../../store';
import { SelectField } from '../../components/fields/SelectField';
import { MoneyNumberField } from '../../components/fields/MoneyNumberField';
import MoneyIcon from '../../components/MoneyIcon';

const LANGUAGE_OPTIONS = [
  { value: 'en' as const, label: 'English' },
  { value: 'lv' as const, label: 'Latvian' },
  { value: 'ru' as const, label: 'Russian' },
];

const RATE_LABEL = (
  <span className="inline-flex items-center gap-1">
    Conversion Rate USD → <MoneyIcon />
  </span>
);

const SettingsConfigSection: React.FC = () => {
  const { language, setLanguage, moneyConversionRate, setMoneyConversionRate } = useUserStore();

  return (
    <div data-test-id="settings-form" className="space-y-4">
      <SelectField
        label="Language"
        value={language}
        onChange={(value) => setLanguage(value as typeof language)}
        options={LANGUAGE_OPTIONS}
        testId="settings-language-select"
      />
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
