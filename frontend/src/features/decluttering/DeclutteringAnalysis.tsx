import type React from 'react';
import { useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import LoadError from '../../components/app/LoadError';
import { Button } from '../../components/ui/button';
import { useAllItems } from '../../item/itemQueries';
import type { Item } from '../../item/itemTypes';
import { routes } from '../../routes';
import { useAnalysis, useRunAnalysis } from './declutteringApi';
import DeclutteringGroupCard from './DeclutteringGroupCard';
import DeclutteringSessions from './DeclutteringSessions';
import { useIsStartingSession, useStartSession } from './sessionsApi';

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

/**
 * The decluttering page: the sessions, the latest analysis, groups of items that may hold excess,
 * each with the button that starts a session on it, and the button that runs a new analysis over
 * the whole catalog.
 */
const DeclutteringAnalysis: React.FC = () => {
  const analysis = useAnalysis();
  const run = useRunAnalysis();
  const start = useStartSession();
  const starting = useIsStartingSession();
  const navigate = useNavigate();
  const { data: items } = useAllItems();
  const itemsById = useMemo(
    () => new Map<string, Item>((items ?? []).map((item) => [item.id, item])),
    [items],
  );

  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-6 md:px-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="theme-heading text-2xl font-bold">Find excess</h1>
          <p className="theme-subtle-text mt-1 text-sm">
            Decluttering reads your catalog, or the part of it you chose in the chat, and the notes
            about you, and proposes groups of items that serve the same purpose. Each group is a
            hypothesis: one of its items may be excess, or every item may have a role.
          </p>
        </div>
        <Button
          type="button"
          onClick={() => run.mutate(null)}
          disabled={run.isPending || analysis.isPending}
          data-test-id="decluttering-run-button"
        >
          {run.isPending
            ? 'Looking…'
            : analysis.data?.itemIds
              ? 'Look at the whole catalog'
              : analysis.data
                ? 'Look again'
                : 'Find excess'}
        </Button>
      </div>
      {run.isPending && (
        <p data-test-id="decluttering-run-pending" className="theme-subtle-text text-sm">
          Reading the catalog and grouping the items. This takes up to two minutes.
        </p>
      )}
      {run.error !== null && (
        <p role="alert" data-test-id="decluttering-run-error" className="text-sm text-destructive">
          {run.error.message}
        </p>
      )}
      <DeclutteringSessions />
      {analysis.isPending ? (
        <p data-test-id="decluttering-analysis-loading" className="theme-subtle-text text-sm">
          Loading…
        </p>
      ) : analysis.isError ? (
        <LoadError
          error={analysis.error}
          message="The last analysis could not be loaded."
          onRetry={() => analysis.refetch()}
          testId="decluttering-analysis-error"
        />
      ) : analysis.data === null ? (
        <p data-test-id="decluttering-analysis-none" className="theme-subtle-text text-sm">
          No analysis yet. The first one reads every item, so add what you own first.
        </p>
      ) : (
        <>
          <p data-test-id="decluttering-analysis-time" className="theme-subtle-text text-sm">
            Last analysis: {dateFormat.format(analysis.data.createdAt)}, over{' '}
            {analysis.data.itemIds
              ? `the ${analysis.data.itemIds.length} items you chose in the chat.`
              : 'the whole catalog.'}
          </p>
          {analysis.data.groups.length === 0 ? (
            <p data-test-id="decluttering-analysis-empty" className="text-sm">
              The analysis found no group of items that serve the same purpose.
            </p>
          ) : (
            <ul data-test-id="decluttering-groups" className="flex flex-col gap-4">
              {analysis.data.groups.map((group, index) => (
                <DeclutteringGroupCard
                  key={group.title}
                  group={group}
                  number={index + 1}
                  itemsById={itemsById}
                  onDiscuss={() =>
                    start.mutate(index, {
                      onSuccess: (session) => navigate(routes.declutteringSession(session.id)),
                    })
                  }
                  starting={start.isPending && start.variables === index}
                  disabled={starting || run.isPending}
                  error={start.isError && start.variables === index ? start.error.message : null}
                />
              ))}
            </ul>
          )}
        </>
      )}
    </main>
  );
};

export default DeclutteringAnalysis;
