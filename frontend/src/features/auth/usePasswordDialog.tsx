import type React from 'react';
import { useState } from 'react';
import { TextField } from '../../components/fields/TextField';
import { Button } from '../../components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '../../components/ui/dialog';
import { MAX_PASSWORD_LENGTH } from './passwords';

type PasswordDialogOptions = {
  title: string;
  message: string;
  confirmLabel: string;
  /** A danger confirmation leads to a deletion, so its button is the filled destructive one. */
  variant?: 'default' | 'danger';
  /** The change, sent with the password. What it throws shows in the dialog, which stays open. */
  run: (password: string) => Promise<void>;
  /**
   * The text of what `run` threw, through `confirmedChangeMessage()` for the password's own
   * failures, or null to close the dialog without a word, as for a dismissed passkey prompt.
   */
  failureMessage: (failure: unknown) => string | null;
};

type DialogState = PasswordDialogOptions & { resolve: (done: boolean) => void };

/**
 * A confirmation that asks for the catalog's current password and runs the change with it. A
 * wrong password, or another failure, shows in the dialog, which stays open for another try.
 * `confirmWithPassword()` resolves true once the change succeeded, and false when the person
 * cancelled it.
 */
export const usePasswordDialog = () => {
  const [state, setState] = useState<DialogState | null>(null);
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [running, setRunning] = useState(false);

  const confirmWithPassword = (options: PasswordDialogOptions) =>
    new Promise<boolean>((resolve) => {
      setPassword('');
      setError('');
      setState({ ...options, resolve });
    });

  const close = (done: boolean) => {
    state?.resolve(done);
    setState(null);
    setPassword('');
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (state === null || password === '') return;
    setError('');
    setRunning(true);
    try {
      await state.run(password);
    } catch (failure) {
      setRunning(false);
      const message = state.failureMessage(failure);
      if (message === null) close(false);
      else setError(message);
      return;
    }
    setRunning(false);
    close(true);
  };

  const passwordDialogNode = state && (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !running) close(false);
      }}
    >
      <DialogContent data-test-id="password-dialog">
        <form className="flex flex-col gap-6" onSubmit={(event) => void handleSubmit(event)}>
          <DialogHeader>
            {/* Clear of the close button in the corner. */}
            <DialogTitle data-test-id="password-dialog-title" className="pr-10">
              {state.title}
            </DialogTitle>
            <DialogDescription data-test-id="password-dialog-message">
              {state.message}
            </DialogDescription>
          </DialogHeader>
          <TextField
            label="Your password"
            type="password"
            value={password}
            onChange={setPassword}
            autoComplete="current-password"
            maxLength={MAX_PASSWORD_LENGTH}
            autoFocus
            disabled={running}
            invalid={Boolean(error)}
            errorMessage={error}
            testId="password-dialog-input"
          />
          <DialogFooter>
            <Button
              type="button"
              variant="ghost"
              onClick={() => close(false)}
              disabled={running}
              data-test-id="password-dialog-cancel-button"
            >
              Cancel
            </Button>
            <Button
              type="submit"
              variant={state.variant === 'danger' ? 'destructive-filled' : 'default'}
              disabled={running || password === ''}
              data-test-id="password-dialog-confirm-button"
            >
              {state.confirmLabel}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );

  return { confirmWithPassword, passwordDialogNode };
};
