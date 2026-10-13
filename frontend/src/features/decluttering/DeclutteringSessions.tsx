import type React from 'react';
import { Link } from 'react-router-dom';
import LoadError from '../../components/app/LoadError';
import { cn } from '../../lib/utils';
import { routes } from '../../routes';
import { useSessions } from './sessionsApi';

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

type DeclutteringSessionsProps = {
  /** The session whose page is open, the current row. */
  currentId: string | undefined;
  /** Called as a row opens its session. */
  onOpen: () => void;
};

/**
 * The decluttering sessions in the page's column, the open ones first, as links to their pages,
 * or nothing while there is none.
 */
const DeclutteringSessions: React.FC<DeclutteringSessionsProps> = ({ currentId, onOpen }) => {
  const sessions = useSessions();
  if (sessions.isPending || (sessions.isSuccess && sessions.data.length === 0)) return null;
  return (
    <section
      data-test-id="decluttering-sessions"
      aria-labelledby="decluttering-sessions-heading"
      className="flex flex-col gap-2"
    >
      <h2 id="decluttering-sessions-heading" className="text-sm text-muted-foreground">
        Sessions
      </h2>
      {sessions.isError ? (
        <LoadError
          error={sessions.error}
          message="The sessions could not be loaded."
          onRetry={() => sessions.refetch()}
          testId="decluttering-sessions-error"
        />
      ) : (
        <ul className="-mx-3 flex flex-col gap-1">
          {sessions.data.map((session) => {
            const current = session.id === currentId;
            return (
              <li key={session.id}>
                <Link
                  to={routes.declutteringSession(session.id)}
                  onClick={onOpen}
                  aria-current={current ? 'true' : undefined}
                  data-test-id="decluttering-session-link"
                  className={cn(
                    'relative flex flex-col rounded-2xl px-3 py-2 transition-colors duration-150 hover:bg-accent',
                    current && 'bg-muted',
                  )}
                >
                  {current && (
                    <span
                      aria-hidden="true"
                      className="absolute inset-y-3 left-0 w-1 rounded-full bg-primary"
                    />
                  )}
                  <span className="font-medium">{session.group.title}</span>
                  <span className="text-sm text-muted-foreground">
                    {session.status === 'open' ? 'Open' : 'Closed'} ·{' '}
                    {dateFormat.format(session.updatedAt)}
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
};

export default DeclutteringSessions;
