import type React from 'react';
import { Link } from 'react-router-dom';
import LoadError from '../../components/app/LoadError';
import { Badge } from '../../components/ui/badge';
import { routes } from '../../routes';
import { useSessions } from './sessionsApi';

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

/** The review sessions, the open ones first, as links to their pages, or nothing while there is none. */
const ReviewSessions: React.FC = () => {
  const sessions = useSessions();
  if (sessions.isPending || (sessions.isSuccess && sessions.data.length === 0)) return null;
  return (
    <section
      data-test-id="review-sessions"
      aria-labelledby="review-sessions-heading"
      className="flex flex-col gap-3"
    >
      <h2 id="review-sessions-heading" className="theme-heading text-lg font-bold">
        Reviews
      </h2>
      {sessions.isError ? (
        <LoadError
          error={sessions.error}
          message="The reviews could not be loaded."
          onRetry={() => sessions.refetch()}
          testId="review-sessions-error"
        />
      ) : (
        <ul className="flex flex-col gap-2">
          {sessions.data.map((session) => (
            <li key={session.id}>
              <Link
                to={routes.reviewSession(session.id)}
                data-test-id="review-session-link"
                className="flex items-center justify-between gap-3 rounded-xl border border-border bg-card px-3 py-2 transition-colors hover:bg-accent"
              >
                <span className="min-w-0">
                  <span className="block truncate font-medium">{session.group.title}</span>
                  <span className="theme-subtle-text block text-sm">
                    {dateFormat.format(session.updatedAt)}
                  </span>
                </span>
                <Badge variant={session.status === 'open' ? 'secondary' : 'outline'}>
                  {session.status}
                </Badge>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};

export default ReviewSessions;
