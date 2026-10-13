import type React from 'react';
import { userMessage } from '../../api/errors';
import { Button } from '../ui/button';

interface LoadErrorProps {
  error: unknown;
  // Shown for every error except an unreachable server.
  message: string;
  onRetry: () => void;
  // The retry button gets `${testId}-retry-button`.
  testId: string;
}

/** A failed load: what failed, in the destructive colour, and a button that tries again. */
const LoadError: React.FC<LoadErrorProps> = ({ error, message, onRetry, testId }) => (
  <div role="alert" data-test-id={testId} className="flex flex-wrap items-center gap-x-4 gap-y-2">
    <p className="text-destructive">{userMessage(error, message)}</p>
    <Button
      type="button"
      variant="outline"
      size="sm"
      onClick={onRetry}
      data-test-id={`${testId}-retry-button`}
    >
      Try again
    </Button>
  </div>
);

export default LoadError;
