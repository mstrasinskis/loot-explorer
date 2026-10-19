import type React from 'react';
import { Outlet, useMatch, useNavigate } from 'react-router-dom';
import AppHeader from '../../components/app/AppHeader';
import { Button } from '../../components/ui/button';
import { cn } from '../../lib/utils';
import { routes } from '../../routes';
import { useUserStore } from '../../store';
import { formatAiCost } from '../../utils/aiUtils';
import { UNKNOWN_ITEM, useCatalog } from './catalog';
import DeclutteringSessions from './DeclutteringSessions';
import { VERDICT_LABELS } from './DeclutteringTarget';
import DeclutteringTrials from './DeclutteringTrials';
import { NOTHING_LINES, useSession, useSessions, useStartSession } from './sessionsApi';
import StartProgress from './StartProgress';

/** What decluttering does. On the phone the header holds the page's name, so the title is unseen. */
const Intro: React.FC<{ className: string }> = ({ className }) => (
  <div className={className}>
    <h1 className="font-heading text-2xl font-medium max-lg:sr-only">Something to let go</h1>
    <p className="max-w-prose text-muted-foreground lg:mt-2">
      Decluttering looks at your things one by one, for the other things you own that could replace
      each of them by what they do, and picks one to talk over: what the others cover, what you
      would lose, and whether to live without it for a while. The chat can do the same for a part of
      your things.
    </p>
  </div>
);

/**
 * The decluttering page, the layout of `/decluttering` and of a session's page under it: a column
 * with the start of a session, the trials and the sessions, and beside it on the desktop the open
 * session, or what decluttering does. A start is a billed call: only the person's click makes
 * one, and it opens the session's page once the session is ready, or says that nothing stands
 * out. On the phone the column is the page, and a session's page replaces it.
 */
const Decluttering: React.FC = () => {
  const sessionId = useMatch(routes.declutteringSession(':id'))?.params.id;
  const { start, step } = useStartSession();
  const showAiCosts = useUserStore((state) => state.showAiCosts);
  const sessions = useSessions();
  const session = useSession(sessionId);
  const navigate = useNavigate();
  const { itemsById } = useCatalog();

  const findTarget = () =>
    start.mutate(null, {
      onSuccess: (result) => {
        if (result.type === 'session') navigate(routes.declutteringSession(result.session.id));
      },
    });
  // The last start's answer, when nothing stood out
  const nothing = start.data?.type === 'nothing' ? start.data : null;

  // The session whose page is open, open or closed, which names the phone's title
  const shownSession = session.data;
  const shownItem = shownSession && itemsById.get(shownSession.target.itemId);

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
            title: shownItem?.name ?? UNKNOWN_ITEM,
            detail: `Decluttering · ${VERDICT_LABELS[shownSession.target.assessment.verdict]}`,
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
          <div className="flex flex-col items-start gap-3">
            <Button
              type="button"
              size="sm"
              variant={sessions.data?.length ? 'outline' : 'heather'}
              onClick={findTarget}
              disabled={start.isPending}
              data-test-id="decluttering-start-button"
            >
              {start.isPending ? 'Looking…' : 'Find something to let go'}
            </Button>
            {start.isPending && (
              <StartProgress step={step} testId="decluttering-start-progress" className="text-sm" />
            )}
            {nothing !== null && !start.isPending && (
              <p
                data-test-id="decluttering-start-nothing"
                role="status"
                className="text-sm text-muted-foreground"
              >
                {NOTHING_LINES[nothing.reason]}
                {showAiCosts && nothing.usage !== null && (
                  <>
                    {' · '}
                    <span data-test-id="decluttering-start-cost" className="whitespace-nowrap">
                      {formatAiCost(nothing.usage.costCents)}
                    </span>
                  </>
                )}
              </p>
            )}
            {start.error !== null && !start.isPending && (
              <p
                role="alert"
                data-test-id="decluttering-start-error"
                className="text-sm text-destructive"
              >
                {start.error.message}
              </p>
            )}
          </div>
          <DeclutteringTrials />
          <DeclutteringSessions currentId={sessionId} onOpen={() => start.reset()} />
        </div>
        {sessionId !== undefined ? <Outlet /> : <Intro className="px-8 pt-2 pb-6 max-lg:hidden" />}
      </main>
    </div>
  );
};

export default Decluttering;
