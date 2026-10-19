import React from 'react';
import { Button } from '../../components/ui/button';
import { useAppDialog } from '../../hooks/useAppDialog';
import { useUserStore } from '../../store';
import { formatAiCost } from '../../utils/aiUtils';
import {
  type FunctionsRefreshDone,
  type FunctionsRefreshItem,
  useRefreshFunctions,
} from './functionsApi';

const things = (count: number): string => `${count} ${count === 1 ? 'thing' : 'things'}`;

/** What a finished run did, in one line, with its cost when the person shows the costs. */
const resultLine = (done: FunctionsRefreshDone, showCost: boolean): string => {
  if (done.total === 0) return 'Nothing to refresh: the catalog is empty.';
  const parts = [`Refreshed ${things(done.generated)} of ${done.total}`];
  if (done.current > 0) parts.push(`${done.current} already current`);
  if (done.changed > 0) parts.push(`${done.changed} edited meanwhile, for the next run`);
  const text = parts.join(', ');
  return showCost && done.usage ? `${text} · ${formatAiCost(done.usage.costCents)}` : text;
};

/**
 * The refresh of the functions: a button that asks the model about every thing whose record the
 * model has not read, with the run's progress under it, then its result, and an alert when it
 * fails, after which the next run goes on from the things that are done.
 */
const SettingsFunctionsSection: React.FC = () => {
  const { dialogNode, showAlert } = useAppDialog();
  const showAiCosts = useUserStore((state) => state.showAiCosts);
  const { mutateAsync: refresh, isPending } = useRefreshFunctions();
  const [progress, setProgress] = React.useState<FunctionsRefreshItem | null>(null);
  const [done, setDone] = React.useState<FunctionsRefreshDone | null>(null);

  const handleRefresh = async () => {
    setDone(null);
    try {
      setDone(await refresh(setProgress));
    } catch (error) {
      console.error('Refresh error:', error);
      void showAlert({
        title: 'Refresh failed',
        message: error instanceof Error ? error.message : 'The functions could not be refreshed.',
        variant: 'danger',
      });
    } finally {
      setProgress(null);
    }
  };

  const status = progress
    ? `${progress.index} of ${progress.total} · ${progress.name}`
    : done
      ? resultLine(done, showAiCosts)
      : null;

  return (
    <div data-test-id="settings-functions-section" className="flex flex-col gap-4">
      <p className="text-sm text-muted-foreground">
        Each thing has its functions, what it can do, which the app reads from its photo. The
        refresh asks the model again about every thing whose record has changed since, and keeps the
        functions you wrote yourself.
      </p>
      <Button
        type="button"
        variant="secondary"
        size="sm"
        className="self-start"
        disabled={isPending}
        onClick={handleRefresh}
        data-test-id="settings-functions-refresh-button"
      >
        {isPending ? 'Refreshing…' : 'Refresh functions'}
      </Button>
      {status && (
        <p
          role="status"
          data-test-id="settings-functions-status"
          className="text-sm text-muted-foreground"
        >
          {status}
        </p>
      )}
      {dialogNode}
    </div>
  );
};

export default SettingsFunctionsSection;
