import type React from 'react';
import { useUserStore } from '../../store';
import { SelectField } from '../../components/fields/SelectField';

const LANGUAGE_OPTIONS = [
  { value: 'en' as const, label: 'English' },
  { value: 'lv' as const, label: 'Latvian' },
  { value: 'ru' as const, label: 'Russian' },
];

const SettingsConfigSection: React.FC = () => {
  const { language, setLanguage } = useUserStore();

  return (
    <div data-test-id="settings-form" className="space-y-4">
      <SelectField
        label="Language"
        value={language}
        onChange={(value) => setLanguage(value as typeof language)}
        options={LANGUAGE_OPTIONS}
        testId="settings-language-select"
      />
    </div>
  );
};

export default SettingsConfigSection;
