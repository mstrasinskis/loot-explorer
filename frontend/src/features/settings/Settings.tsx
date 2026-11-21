import type React from 'react';
import ContentSection from '../../components/app/ContentSection';
import SettingsAccountSection from '../auth/SettingsAccountSection';
import SettingsAiStatsSection from './SettingsAiStatsSection';
import SettingsCatalogSection from './SettingsCatalogSection';
import SettingsFunctionsSection from './SettingsFunctionsSection';
import SettingsPasskeysSection from '../auth/SettingsPasskeysSection';
import SettingsProfileSection from './SettingsProfileSection';
import SettingsVersionSection from './SettingsVersionSection';

/**
 * The settings: the account, the passkeys, the notes about the person, the AI use, the functions,
 * the export and import of the catalog, and the app's version with its source, in one column on
 * the phone, and on the desktop with the notes in a column of their own on the right.
 */
const Settings: React.FC = () => (
  <main
    data-test-id="settings-form-container"
    className="mx-auto flex w-full max-w-6xl flex-col gap-8 px-6 pt-2 pb-12 lg:px-8"
  >
    <h1 className="font-heading text-2xl font-medium max-lg:sr-only">Settings</h1>
    {/* Five of twelve columns for the sections on the left, and seven for the notes, whose padding
        is the gap between them. The notes span a seventh, empty row, which takes their extra
        height, so that the sections on the left keep their gaps. */}
    <div className="flex flex-col gap-8 lg:grid lg:grid-cols-12 lg:items-start lg:gap-x-0">
      <ContentSection title="Account" className="lg:col-span-5">
        <SettingsAccountSection />
      </ContentSection>
      <ContentSection title="Passkeys" className="lg:col-span-5">
        <SettingsPasskeysSection />
      </ContentSection>
      <ContentSection
        title="About you"
        className="lg:col-span-7 lg:col-start-6 lg:row-span-7 lg:row-start-1 lg:pl-18"
      >
        <SettingsProfileSection />
      </ContentSection>
      <ContentSection title="AI use" className="lg:col-span-5">
        <SettingsAiStatsSection />
      </ContentSection>
      <ContentSection title="Functions" className="lg:col-span-5">
        <SettingsFunctionsSection />
      </ContentSection>
      <ContentSection title="Export and import" className="lg:col-span-5">
        <SettingsCatalogSection />
      </ContentSection>
      <ContentSection title="Version" className="lg:col-span-5">
        <SettingsVersionSection />
      </ContentSection>
    </div>
  </main>
);

export default Settings;
