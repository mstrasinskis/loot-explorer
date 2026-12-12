import { useState } from 'react';
import { userMessage } from '../../api/errors';
import { Button } from '../../components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '../../components/ui/dialog';
import { readConfirmationOptions } from './passkeysApi';
import { getAssertion, isCeremonyCancelled } from './webauthn';

type Confirmation = Record<string, unknown>;

const NOT_THIS_CATALOGS_MESSAGE =
  "This passkey isn't one of this catalog's. Choose one of the catalog's passkeys.";
const CONFIRMATION_EXPIRED_MESSAGE = 'The confirmation timed out. Try again.';

type ConfirmationOptions = {
  title: string;
  message: string;
  confirmLabel: string;
  /** A danger confirmation leads to a deletion, so its button is the filled destructive one. */
  variant?: 'default' | 'danger';
  /**
   * A second step after the passkey, for a change that needs a second prompt of the browser, as a
   * new passkey does: the dialog shows its text and button, whose press runs the change. A
   * browser may give one prompt per press, as WebKit does.
   */
  nextStep?: { message: string; confirmLabel: string };
  /** The change, sent with the passkey's assertion. What it throws shows in the dialog. */
  run: (confirmation: Confirmation) => Promise<void>;
  /**
   * The text of what `run` threw, through `confirmationMessage()` for the confirmation's own
   * failures, or null to say nothing, as for a dismissed prompt.
   */
  failureMessage: (failure: unknown) => string | null;
};

type DialogState = ConfirmationOptions & {
  resolve: (done: boolean) => void;
  // The assertion that the first step made, while the dialog shows the next step
  confirmation: Confirmation | null;
};

/**
 * The text of a failed change that a passkey confirms: a passkey of another catalog, a challenge
 * that expired, or else `fallback` beside the feature's texts.
 */
export const confirmationMessage = (
  failure: unknown,
  fallback: string,
  messages: Parameters<typeof userMessage>[2] = {},
): string =>
  userMessage(failure, fallback, {
    unconfirmed: NOT_THIS_CATALOGS_MESSAGE,
    invalid_request: CONFIRMATION_EXPIRED_MESSAGE,
    ...messages,
  });

/**
 * A confirmation by a passkey of the catalog: the dialog says what the change does, its button
 * asks the browser for a passkey, and the change runs with the passkey's assertion. A failure
 * shows in the dialog, which stays open for another try, and so does a dismissed prompt, without
 * a word. `confirmWithPasskey()` resolves true once the change succeeded, and false when the
 * person cancelled it.
 */
export const usePasskeyConfirmation = () => {
  const [state, setState] = useState<DialogState | null>(null);
  const [error, setError] = useState('');
  const [running, setRunning] = useState(false);

  const confirmWithPasskey = (options: ConfirmationOptions) =>
    new Promise<boolean>((resolve) => {
      setError('');
      setState({ ...options, resolve, confirmation: null });
    });

  const close = (done: boolean) => {
    state?.resolve(done);
    setState(null);
  };

  const fail = (failure: unknown, current: DialogState) => {
    setRunning(false);
    if (isCeremonyCancelled(failure)) return;
    setError(current.failureMessage(failure) ?? '');
  };

  const handleConfirm = async () => {
    if (state === null) return;
    setError('');
    setRunning(true);
    try {
      let confirmation = state.confirmation;
      if (confirmation === null) {
        confirmation = await getAssertion((await readConfirmationOptions()).request);
        if (state.nextStep !== undefined) {
          // The next press runs the change, with a prompt of its own.
          setState({ ...state, confirmation });
          setRunning(false);
          return;
        }
      }
      await state.run(confirmation);
    } catch (failure) {
      // A change that failed after the next step needs a confirmation again, which it may have
      // spent, unless the person dismissed the prompt before anything was sent.
      if (state.confirmation !== null && !isCeremonyCancelled(failure)) {
        setState({ ...state, confirmation: null });
      }
      fail(failure, state);
      return;
    }
    setRunning(false);
    close(true);
  };

  const onNextStep = state !== null && state.confirmation !== null && state.nextStep !== undefined;

  const confirmationDialogNode = state && (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !running) close(false);
      }}
    >
      <DialogContent data-test-id="passkey-confirmation-dialog">
        <DialogHeader>
          {/* Clear of the close button in the corner. */}
          <DialogTitle data-test-id="passkey-confirmation-title" className="pr-10">
            {state.title}
          </DialogTitle>
          <DialogDescription data-test-id="passkey-confirmation-message">
            {onNextStep ? state.nextStep?.message : state.message}
          </DialogDescription>
        </DialogHeader>
        {error && (
          <p
            role="alert"
            className="text-sm text-destructive"
            data-test-id="passkey-confirmation-error"
          >
            {error}
          </p>
        )}
        <DialogFooter>
          <Button
            type="button"
            variant="ghost"
            onClick={() => close(false)}
            disabled={running}
            data-test-id="passkey-confirmation-cancel-button"
          >
            Cancel
          </Button>
          <Button
            type="button"
            variant={state.variant === 'danger' ? 'destructive-filled' : 'default'}
            onClick={() => void handleConfirm()}
            disabled={running}
            data-test-id="passkey-confirmation-confirm-button"
          >
            {onNextStep ? state.nextStep?.confirmLabel : state.confirmLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );

  return { confirmWithPasskey, confirmationDialogNode };
};
