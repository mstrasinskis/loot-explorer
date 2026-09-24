import type React from 'react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import {
  buildUsageBarText,
  clampPercent,
  exportDatabaseSnapshot,
  formatBytes,
  importDatabaseSnapshot,
  readDbStats,
  type DbStats,
} from './storage/storageTransfer';
import { ITEM_QUERY_KEY } from '../../itemQueries';
import { Button } from '../../components/ui/button';

type SettingsStorageSectionProps = {
  refreshSignal: number;
  onImportCompleted?: () => void;
  onBusyChange?: (isBusy: boolean) => void;
};

const SettingsStorageSection: React.FC<SettingsStorageSectionProps> = ({
  onImportCompleted,
  onBusyChange,
}) => {
  const [isExporting, setIsExporting] = useState(false);
  const [isImporting, setIsImporting] = useState(false);
  const [transferStatus, setTransferStatus] = useState('');
  const [transferError, setTransferError] = useState('');
  const [dbStats, setDbStats] = useState<DbStats>({ usedBytes: 0, quotaBytes: null });
  const [isStatsLoading, setIsStatsLoading] = useState(true);
  const [statsError, setStatsError] = useState('');
  const importInputRef = useRef<HTMLInputElement>(null);
  const queryClient = useQueryClient();

  const refreshDbStats = useCallback(async () => {
    try {
      setStatsError('');
      setIsStatsLoading(true);
      setDbStats(await readDbStats());
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Failed to read indexedDB stats';
      setStatsError(message);
    } finally {
      setIsStatsLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshDbStats();
  }, [refreshDbStats]);

  useEffect(() => {
    onBusyChange?.(isExporting || isImporting);
  }, [isExporting, isImporting, onBusyChange]);

  const handleExport = async () => {
    try {
      setTransferError('');
      setIsExporting(true);
      await exportDatabaseSnapshot(setTransferStatus);
      setTransferStatus('Export complete.');
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Export failed';
      setTransferError(message);
      setTransferStatus('');
    } finally {
      setIsExporting(false);
    }
  };

  const handleStartImport = () => {
    setTransferError('');
    importInputRef.current?.click();
  };

  const handleImportFileSelected = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;

    try {
      setTransferError('');
      setIsImporting(true);
      const { importedItemCount } = await importDatabaseSnapshot(file, setTransferStatus);
      await queryClient.invalidateQueries({ queryKey: ITEM_QUERY_KEY });
      setTransferStatus(`Import complete. Processed ${importedItemCount} items.`);
      await refreshDbStats();
      onImportCompleted?.();
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Import failed';
      setTransferError(message);
      setTransferStatus('');
    } finally {
      setIsImporting(false);
    }
  };

  const usagePercentValue =
    dbStats.quotaBytes !== null && dbStats.quotaBytes > 0
      ? (dbStats.usedBytes / dbStats.quotaBytes) * 100
      : null;
  const barFillPercent = usagePercentValue === null ? 0 : clampPercent(usagePercentValue);
  const usageBarText = isStatsLoading ? 'Loading...' : buildUsageBarText(usagePercentValue);
  const usageTooltip = isStatsLoading
    ? 'Loading IndexedDB usage details...'
    : `IndexedDB usage: ${formatBytes(dbStats.usedBytes)} of ${dbStats.quotaBytes !== null ? formatBytes(dbStats.quotaBytes) : 'unknown quota'}`;

  return (
    <div className="space-y-3">
      <div className="space-y-1">
        <div
          data-test-id="settings-db-usage-bar"
          title={usageTooltip}
          className="relative max-w-2xs h-8 overflow-hidden rounded-md border border-slate-200 bg-slate-50 dark:border-slate-700 dark:bg-slate-950"
        >
          <div
            className="absolute inset-y-0 left-0 bg-blue-200 dark:bg-blue-900"
            style={{ width: `${barFillPercent}%` }}
          />
          <div className="absolute inset-0 flex items-center justify-center px-2">
            <span className="font-mono text-[11px] font-semibold tracking-tight text-slate-700 dark:text-slate-200">
              {usageBarText}
            </span>
          </div>
        </div>
      </div>

      {statsError && (
        <div
          data-test-id="settings-db-stats-error"
          className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-600 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300"
        >
          {statsError}
        </div>
      )}

      <div className="flex gap-1">
        <Button
          type="button"
          onClick={handleExport}
          disabled={isExporting || isImporting}
          data-test-id="settings-export-button"
          variant="default"
        >
          {isExporting ? 'Exporting...' : 'Export'}
        </Button>

        <Button
          type="button"
          onClick={handleStartImport}
          disabled={isImporting || isExporting}
          data-test-id="settings-import-button"
          variant="secondary"
        >
          {isImporting ? 'Importing...' : 'Import'}
        </Button>
      </div>

      <input
        ref={importInputRef}
        type="file"
        accept=".gz,application/gzip"
        data-test-id="settings-import-input"
        onChange={handleImportFileSelected}
        className="hidden"
      />

      {(isExporting || isImporting || transferStatus) && (
        <div className="flex items-center gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-600 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300">
          {(isExporting || isImporting) && (
            <span className="h-3 w-3 animate-spin rounded-full border-2 border-slate-400 border-t-transparent dark:border-slate-500"></span>
          )}
          <span data-test-id="settings-transfer-status">{transferStatus || 'Working...'}</span>
        </div>
      )}

      {transferError && (
        <div
          data-test-id="settings-transfer-error"
          className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-600 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300"
        >
          {transferError}
        </div>
      )}
    </div>
  );
};

export default SettingsStorageSection;
