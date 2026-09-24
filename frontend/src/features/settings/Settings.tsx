import type React from 'react';
import SettingsAccountSection from './SettingsAccountSection';
import SettingsConfigSection from './SettingsConfigSection';
import SettingsAiStatsSection from './SettingsAiStatsSection';

const PageBlock: React.FC<{ alt?: boolean; children: React.ReactNode }> = ({ alt, children }) => (
  <section className={alt ? 'bg-muted/40' : ''}>
    <div className="mx-auto grid max-w-6xl grid-cols-12 gap-8 px-4 py-8 md:px-8 md:py-12">
      {children}
    </div>
  </section>
);

const Settings: React.FC = () => {
  return (
    <div data-test-id="settings-form-container">
      <PageBlock>
        <div className="col-span-12 md:col-span-3">
          <h2 className="theme-subtle-text text-xs font-black uppercase tracking-widest">
            Account
          </h2>
        </div>
        <div className="col-span-12 md:col-span-9">
          <SettingsAccountSection />
        </div>
      </PageBlock>

      <PageBlock alt>
        <div className="col-span-12 md:col-span-3">
          <h2 className="theme-subtle-text text-xs font-black uppercase tracking-widest">
            Currency
          </h2>
        </div>
        <div className="col-span-12 md:col-span-9">
          <SettingsConfigSection />
        </div>
      </PageBlock>

      <PageBlock>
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
