import type React from 'react';
import PageBlock from '../../components/app/PageBlock';
import SettingsAccountSection from './SettingsAccountSection';
import SettingsConfigSection from './SettingsConfigSection';
import SettingsProfileSection from './SettingsProfileSection';
import SettingsAiStatsSection from './SettingsAiStatsSection';

const Settings: React.FC = () => {
  return (
    <div data-test-id="settings-form-container">
      <PageBlock className="py-8 md:py-12">
        <div className="col-span-12 md:col-span-3">
          <h2 className="theme-subtle-text text-xs font-black uppercase tracking-widest">
            Account
          </h2>
        </div>
        <div className="col-span-12 md:col-span-9">
          <SettingsAccountSection />
        </div>
      </PageBlock>

      <PageBlock alt className="py-8 md:py-12">
        <div className="col-span-12 md:col-span-3">
          <h2 className="theme-subtle-text text-xs font-black uppercase tracking-widest">
            About you
          </h2>
        </div>
        <div className="col-span-12 md:col-span-9">
          <SettingsProfileSection />
        </div>
      </PageBlock>

      <PageBlock className="py-8 md:py-12">
        <div className="col-span-12 md:col-span-3">
          <h2 className="theme-subtle-text text-xs font-black uppercase tracking-widest">
            Currency
          </h2>
        </div>
        <div className="col-span-12 md:col-span-9">
          <SettingsConfigSection />
        </div>
      </PageBlock>

      <PageBlock alt className="py-8 md:py-12">
        <div className="col-span-12 md:col-span-3">
          <h2 className="theme-subtle-text text-xs font-black uppercase tracking-widest">AI</h2>
        </div>
        <div className="col-span-12 md:col-span-9">
          <SettingsAiStatsSection />
        </div>
      </PageBlock>
    </div>
  );
};

export default Settings;
