import type React from 'react';
import { Outlet, useMatch, useNavigate } from 'react-router-dom';
import AppHeader from '../../components/app/AppHeader';
import LoadError from '../../components/app/LoadError';
import { Button } from '../../components/ui/button';
import { useIsDesktop } from '../../hooks/useIsDesktop';
import type { Item } from '../../item/itemTypes';
import { cn } from '../../lib/utils';
import { routes } from '../../routes';
import { useUserStore } from '../../store';
import { formatAiCost } from '../../utils/aiUtils';
import { things } from '../../utils/formatUtils';
import { type DeclutteringGroup, useAnalysis, useRunAnalysis } from './declutteringApi';
import DeclutteringGroupDetail from './DeclutteringGroupDetail';
import DeclutteringSessions from './DeclutteringSessions';
import DeclutteringTrials from './DeclutteringTrials';
import { isSameGroup, useCatalog } from './groups';
import { useSession, useSessions, useStartSession } from './sessionsApi';

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

/** What decluttering does. On the phone the header holds the page's name, so the title is unseen. */
const Intro: React.FC<{ className: string }> = ({ className }) => (
  <div className={className}>
    <h1 className="font-heading text-2xl font-medium max-lg:sr-only">Find excess</h1>
    <p className="max-w-prose text-muted-foreground lg:mt-2">
      Decluttering reads your catalog, or the part of it you chose in the chat, and the notes about
      you, and proposes groups of things that serve the same purpose. Each group is a hypothesis:
      one of its things may be excess, or each may have a role. Open a group to talk it over.
    </p>
  </div>
);

type StartStateProps = { error: Error | null; onRetry: () => void };

/** A group's session while it starts, or why it did not. */
const StartState: React.FC<StartStateProps> = ({ error, onRetry }) =>
  error === null ? (
    <p
      data-test-id="decluttering-group-starting"
      role="status"
      className="animate-pulse text-muted-foreground"
    >
      Reading the group and ranking its things. This takes up to two minutes.
    </p>
  ) : (
    <LoadError
      error={error}
      message={error.message}
      onRetry={onRetry}
      testId="decluttering-group-error"
    />
  );

type GroupRowProps = {
  group: DeclutteringGroup;
  /** The group's items in the catalog, or null while it loads. */
  items: Item[] | null;
  /** The status of the group's latest session, or none. */
  sessionStatus: 'open' | 'closed' | undefined;
  /** Whether the group is open beside the column, or its session is starting. */
  current: boolean;
  disabled: boolean;
  onOpen: () => void;
  /** Under the row on the phone: its session's start. */
  children?: React.ReactNode;
};

/** A group of the analysis, which opens its session, or starts one. */
const GroupRow: React.FC<GroupRowProps> = ({
  group,
  items,
  sessionStatus,
  current,
  disabled,
  onOpen,
  children,
}) => {
  const gone = items?.length === 0;
  return (
    <li data-test-id="decluttering-group" className="flex flex-col gap-2">
      <button
        type="button"
        onClick={onOpen}
        disabled={disabled || gone}
        aria-current={current ? 'true' : undefined}
        data-test-id="decluttering-group-discuss-button"
        className={cn(
          'relative flex flex-col rounded-2xl px-3 py-2 text-left transition-colors duration-150 hover:bg-accent disabled:pointer-events-none',
          current ? 'bg-muted' : 'disabled:opacity-50',
        )}
      >
        {current && (
          <span
            aria-hidden="true"
            className="absolute inset-y-3 left-0 w-1 rounded-full bg-primary"
          />
        )}
        <span className="font-medium">{group.title}</span>
        <span className="text-sm text-muted-foreground">
          {gone ? 'No longer in the catalog' : things(items?.length ?? group.itemIds.length)}
          {!gone && sessionStatus !== undefined && ` · session ${sessionStatus}`}
        </span>
      </button>
      {children}
    </li>
  );
};

/**
 * The decluttering page, the layout of `/decluttering` and of a session's page under it: a column
 * with the groups of the latest analysis, the trials, the sessions and the analysis's run, and
 * beside it on the desktop the open group with its session, or what decluttering does. Opening a
 * group opens its open session, or starts one, a billed call: only the person's click does it. On
 * the phone the column is the page, and a session's page replaces it.
 */
const Decluttering: React.FC = () => {
  const sessionId = useMatch(routes.declutteringSession(':id'))?.params.id;
  const analysis = useAnalysis();
  const run = useRunAnalysis();
  const showAiCosts = useUserStore((state) => state.showAiCosts);
  const sessions = useSessions();
  const session = useSession(sessionId);
  const start = useStartSession();
  const navigate = useNavigate();
  const isDesktop = useIsDesktop();
  const { itemsOf } = useCatalog();

  const groups = analysis.data?.groups ?? [];
  // The group whose session is starting, or did not start, while no session's page is open.
  const opening =
    sessionId === undefined && (start.isPending || start.isError) ? start.variables : undefined;
  const openingGroup = opening === undefined ? undefined : groups[opening];

  const openGroup = (index: number) => {
    const group = groups[index];
    if (group === undefined) return;
    const open = sessions.data?.find(
      (summary) => summary.status === 'open' && isSameGroup(summary.group, group),
    );
    if (open !== undefined) {
      start.reset();
      if (open.id !== sessionId) navigate(routes.declutteringSession(open.id));
      return;
    }
    if (sessionId !== undefined) navigate(routes.decluttering);
    start.mutate(index, {
      onSuccess: (started) => navigate(routes.declutteringSession(started.id)),
    });
  };

  // The session whose page is open, open or closed.
  const shownSession = session.data;
  const shownItems = shownSession && itemsOf(shownSession.group);

  return (
    <div className="flex min-h-dvh flex-col lg:h-dvh">
      <AppHeader
        title="Decluttering"
        back={
          sessionId === undefined
            ? { to: routes.home, testId: 'decluttering-back-home-link' }
            : { to: routes.decluttering, testId: 'decluttering-session-back-link' }
        }
        phoneTitle={
          shownSession && {
            title: shownSession.group.title,
            detail: `Decluttering · ${things(shownItems?.length ?? shownSession.group.itemIds.length)}`,
          }
        }
      />
      <main className="flex flex-1 flex-col lg:min-h-0 lg:flex-row">
        <div
          className={cn(
            'flex flex-col gap-8 px-6 pt-2 pb-6 lg:w-68 lg:shrink-0 lg:overflow-y-auto lg:border-r lg:border-border lg:px-8',
            sessionId !== undefined && 'max-lg:hidden',
          )}
        >
          <Intro className="lg:hidden" />
          <section aria-labelledby="decluttering-groups-heading" className="flex flex-col gap-2">
            <h2 id="decluttering-groups-heading" className="text-sm text-muted-foreground">
              Groups
            </h2>
            {analysis.isPending ? (
              <div
                data-test-id="decluttering-analysis-loading"
                role="status"
                className="flex flex-col gap-2"
              >
                <span className="sr-only">Loading…</span>
                <div className="h-16 animate-pulse rounded-2xl bg-muted" />
                <div className="h-16 animate-pulse rounded-2xl bg-muted" />
              </div>
            ) : analysis.isError ? (
              <LoadError
                error={analysis.error}
                message="The last analysis could not be loaded."
                onRetry={() => analysis.refetch()}
                testId="decluttering-analysis-error"
              />
            ) : analysis.data === null ? (
              <p data-test-id="decluttering-analysis-none">
                No analysis yet. It reads all your things, so add what you own first.
              </p>
            ) : groups.length === 0 ? (
              <p data-test-id="decluttering-analysis-empty">
                The analysis found no group of things that serve the same purpose.
              </p>
            ) : (
              <ul data-test-id="decluttering-groups" className="-mx-3 flex flex-col gap-1">
                {groups.map((group, index) => (
                  <GroupRow
                    key={group.title}
                    group={group}
                    items={itemsOf(group)}
                    sessionStatus={
                      sessions.data?.find((summary) => isSameGroup(summary.group, group))?.status
                    }
                    current={
                      opening === index ||
                      (shownSession !== undefined && isSameGroup(shownSession.group, group))
                    }
                    // Until the sessions are read, an open one could not be found, and a second
                    // session would start.
                    disabled={!sessions.isSuccess || start.isPending || run.isPending}
                    onOpen={() => openGroup(index)}
                  >
                    {!isDesktop && opening === index && (
                      <div className="px-3">
                        <StartState error={start.error} onRetry={() => openGroup(index)} />
                      </div>
                    )}
                  </GroupRow>
                ))}
              </ul>
            )}
          </section>
          <DeclutteringTrials />
          <DeclutteringSessions currentId={sessionId} onOpen={() => start.reset()} />
          {/* At the foot of the column on the desktop, but next to the first run's invitation. */}
          <div className={cn('flex flex-col items-start gap-3', analysis.data && 'lg:mt-auto')}>
            {analysis.data && (
              <p
                data-test-id="decluttering-analysis-time"
                className="text-sm text-muted-foreground"
              >
                Analysis of {dateFormat.format(analysis.data.createdAt)},{' '}
                {analysis.data.itemIds
                  ? `of the ${things(analysis.data.itemIds.length)} you chose in the chat`
                  : 'of the whole catalog'}
                {showAiCosts && analysis.data.usage !== null && (
                  <>
                    {' · '}
                    <span data-test-id="decluttering-analysis-cost">
                      {formatAiCost(analysis.data.usage.costCents)}
                    </span>
                  </>
                )}
              </p>
            )}
            <Button
              type="button"
              size="sm"
              variant={analysis.data ? 'outline' : 'heather'}
              onClick={() => run.mutate(null)}
              disabled={run.isPending || analysis.isPending || start.isPending}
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
            {run.isPending && (
              <p
                data-test-id="decluttering-run-pending"
                role="status"
                className="animate-pulse text-sm text-muted-foreground"
              >
                Reading the catalog and grouping the things. This takes up to two minutes.
              </p>
            )}
            {run.error !== null && (
              <p
                role="alert"
                data-test-id="decluttering-run-error"
                className="text-sm text-destructive"
              >
                {run.error.message}
              </p>
            )}
          </div>
        </div>
        {sessionId !== undefined ? (
          <Outlet />
        ) : isDesktop && openingGroup !== undefined && opening !== undefined ? (
          <DeclutteringGroupDetail group={openingGroup}>
            <div className="px-6 pt-2 pb-6">
              <StartState error={start.error} onRetry={() => openGroup(opening)} />
            </div>
          </DeclutteringGroupDetail>
        ) : (
          <Intro className="px-8 pt-2 pb-6 max-lg:hidden" />
        )}
      </main>
    </div>
  );
};

export default Decluttering;
