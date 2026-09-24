import type React from 'react';
import { SERVER_UNREACHABLE_MESSAGE, ServerUnreachableError } from '../../api/client';
import { Button } from '../ui/button';

interface LoadErrorProps {
  error: unknown;
  // Shown for every error except an unreachable server.
  message: string;
  onRetry: () => void;
  // The retry button gets `${testId}-retry-button`.
  testId: string;
}

const LoadError: React.FC<LoadErrorProps> = ({ error, message, onRetry, testId }) => (
  <div
    role="alert"
    data-test-id={testId}
    className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-600 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300"
  >
    <span>{error instanceof ServerUnreachableError ? SERVER_UNREACHABLE_MESSAGE : message}</span>
    <Button
      type="button"
      variant="outline"
      size="sm"
      onClick={onRetry}
      data-test-id={`${testId}-retry-button`}
    >
      Retry
    </Button>
  </div>
);

export default LoadError;
