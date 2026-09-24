import type React from 'react';
import { useState } from 'react';
import { useClearAllItemData } from '../../itemQueries';
import { Button } from '../../components/ui/button';

type SettingsDevToolsProps = {
  disabled?: boolean;
  onDataChanged?: () => Promise<void> | void;
};

const SettingsDevTools: React.FC<SettingsDevToolsProps> = ({ disabled = false, onDataChanged }) => {
  const [isDevProcessing, setIsDevProcessing] = useState(false);
  const [devStatus, setDevStatus] = useState('');
  const [devError, setDevError] = useState('');
  const { mutateAsync: clearAllItemData } = useClearAllItemData();

  const handleClearItems = async () => {
    try {
      setDevError('');
      setDevStatus('Clearing items...');
      setIsDevProcessing(true);

      await clearAllItemData();
      setDevStatus('Cleared all items.');
      if (onDataChanged) {
        await onDataChanged();
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Failed to clear items.';
      setDevError(message);
      setDevStatus('');
    } finally {
      setIsDevProcessing(false);
    }
  };

  const isDisabled = isDevProcessing || disabled;

  return (
    <div data-test-id="settings-dev-tools-section" className="space-y-3">
      <Button
        type="button"
        onClick={handleClearItems}
        disabled={isDisabled}
        data-test-id="settings-clear-items-button"
        variant="destructive"
      >
        {isDevProcessing ? 'Processing...' : 'Clear Items'}
      </Button>

      {(isDevProcessing || devStatus) && (
        <div className="flex items-center gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-600 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300">
          {isDevProcessing && (
            <span className="h-3 w-3 animate-spin rounded-full border-2 border-slate-400 border-t-transparent dark:border-slate-500"></span>
          )}
          <span data-test-id="settings-dev-status">{devStatus || 'Working...'}</span>
        </div>
      )}

      {devError && (
        <div
          data-test-id="settings-dev-error"
          className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-600 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300"
        >
          {devError}
        </div>
      )}
    </div>
  );
};

export default SettingsDevTools;
