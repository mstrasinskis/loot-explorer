import type React from 'react';
import LoadError from '../../components/app/LoadError';
import { useAppVersion } from './versionApi';

/**
 * The version of the app that the server runs, which a report of a problem names, and a link to
 * its source, which the license offers to whoever uses the app. A failed read shows its error here
 * alone.
 */
const SettingsVersionSection: React.FC = () => {
  const { data, error, isError, isFetching, refetch } = useAppVersion();

  return (
    <div data-test-id="settings-version-section" className="flex flex-col gap-3">
      {data ? (
        <>
          <p>
            Loot Explorer{' '}
            <span className="font-medium tabular-nums" data-test-id="settings-version">
              {data.version}
            </span>
          </p>
          <p className="text-sm text-muted-foreground">
            Free software under the GNU Affero General Public License. Name this version when you
            report a problem.
          </p>
          <a
            href={data.sourceUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="self-start underline underline-offset-4 hover:text-muted-foreground"
            data-test-id="settings-source-link"
          >
            Source code<span className="sr-only"> (opens in a new tab)</span>
          </a>
        </>
      ) : isError && !isFetching ? (
        <LoadError
          error={error}
          message="Couldn't read the version."
          onRetry={() => void refetch()}
          testId="settings-version-error"
        />
      ) : (
        <div role="status" className="h-5 w-40 animate-pulse rounded-full bg-muted">
          <span className="sr-only">Loading…</span>
        </div>
      )}
    </div>
  );
};

export default SettingsVersionSection;
