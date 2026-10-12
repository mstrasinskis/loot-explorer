import React from 'react';
import { useUserStore } from '../../store';
import { TextField } from '../../components/fields/TextField';

const SettingsConfigSection: React.FC = () => {
  const { moneyConversionRate, setMoneyConversionRate } = useUserStore();
  // The input keeps its text while the rate is typed: "0." is not a rate yet, and an empty
  // input leaves the stored rate as it was.
  const [draft, setDraft] = React.useState(() => String(moneyConversionRate));

  return (
    <div data-test-id="settings-form">
      <TextField
        label="Exchange rate from US dollars"
        description="Prices come in US dollars. Change the rate to see them in your currency."
        type="number"
        min={0}
        step="0.01"
        value={draft}
        onChange={(next) => {
          setDraft(next);
          const rate = Number(next);
          if (rate > 0) setMoneyConversionRate(rate);
        }}
        testId="settings-money-conversion-rate"
        className="w-36"
      />
    </div>
  );
};

export default SettingsConfigSection;
