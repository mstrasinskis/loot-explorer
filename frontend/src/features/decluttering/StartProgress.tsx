import type React from 'react';
import { cn } from '../../lib/utils';
import type { StartStep } from './sessionsApi';

// What each step of a start says while it runs.
const STEP_LINES: Record<StartStep, string> = {
  replacements: 'Looking for the things that could replace each other…',
  assessment: 'Judging what the replacements cover. This takes up to two minutes.',
  opening: 'Opening the session. This takes up to two minutes.',
};

type StartProgressProps = {
  /** The step the start is at, or null before its first step. */
  step: StartStep | null;
  testId: string;
  className?: string;
};

/** The line under a start of decluttering while it runs: the step it is at. */
const StartProgress: React.FC<StartProgressProps> = ({ step, testId, className }) => (
  <p
    data-test-id={testId}
    role="status"
    className={cn('animate-pulse text-muted-foreground', className)}
  >
    {step === null ? 'Starting…' : STEP_LINES[step]}
  </p>
);

export default StartProgress;
