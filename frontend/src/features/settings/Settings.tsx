import type React from 'react';
import { useCallback, useState } from 'react';
import SettingsAccountSection from './SettingsAccountSection';
import SettingsDevTools from './SettingsDevTools';
import SettingsConfigSection from './SettingsConfigSection';
import SettingsStorageSection from './SettingsStorageSection';
import SettingsAiStatsSection from './SettingsAiStatsSection';

const PageBlock: React.FC<{ alt?: boolean; children: React.ReactNode }> = ({ alt, children }) => (
  <section className={alt ? 'bg-muted/40' : ''}>
    <div className="mx-auto grid max-w-6xl grid-cols-12 gap-8 px-4 py-8 md:px-8 md:py-12">
      {children}
    </div>
  </section>
);

const Settings: React.FC = () => {
  const [storageRefreshSignal, setStorageRefreshSignal] = useState(0);
  const [aiRefreshSignal, setAiRefreshSignal] = useState(0);
  const [isStorageBusy, setIsStorageBusy] = useState(false);

  const triggerStorageRefresh = useCallback(() => {
    setStorageRefreshSignal((value) => value + 1);
  }, []);

  const triggerAiRefresh = useCallback(() => {
    setAiRefreshSignal((value) => value + 1);
  }, []);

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
          <h2 className="theme-subtle-text text-xs font-black uppercase tracking-widest">
            Storage
          </h2>
        </div>
        <div className="col-span-12 md:col-span-9">
          <SettingsStorageSection
            refreshSignal={storageRefreshSignal}
            onImportCompleted={triggerAiRefresh}
            onBusyChange={setIsStorageBusy}
          />
        </div>
      </PageBlock>

      <PageBlock alt>
        <div className="col-span-12 md:col-span-3">
          <h2 className="theme-subtle-text text-xs font-black uppercase tracking-widest">AI</h2>
        </div>
        <div className="col-span-12 md:col-span-9">
          <SettingsAiStatsSection refreshSignal={aiRefreshSignal} />
        </div>
      </PageBlock>

      <PageBlock>
        <div className="col-span-12 md:col-span-3">
          <h2 className="theme-subtle-text text-xs font-black uppercase tracking-widest">
            Dev Tools
          </h2>
        </div>
        <div className="col-span-12 md:col-span-9">
          <SettingsDevTools disabled={isStorageBusy} onDataChanged={triggerStorageRefresh} />
        </div>
      </PageBlock>
    </div>
  );
};

export default Settings;
