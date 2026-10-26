import { useMutation } from '@tanstack/react-query';
import type React from 'react';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { closeCatalog } from './authState';
import { ApiRequestError, userMessage } from '../../api/errors';
import LoadError from '../../components/app/LoadError';
import { TextField } from '../../components/fields/TextField';
import { Button } from '../../components/ui/button';
import { useAppDialog } from '../../hooks/useAppDialog';
import { routes } from '../../routes';
import { useUserStore } from '../../store';
import { useAccount } from './accountApi';
import {
  confirmWithPasskey,
  keyChangeMessage,
  sendConfirmed,
  withConfirmationNote,
} from './confirmation';
import {
  deletePasskey,
  endAllSignIns,
  readPasskeyOptions,
  registerPasskey,
  usePasskeys,
} from './passkeysApi';
import {
  createPasskey,
  getAssertion,
  isCeremonyCancelled,
  isCeremonyRefusal,
  isPasskeySupported,
} from './webauthn';

// The API's limit of a passkey's name.
const MAX_LABEL_LENGTH = 40;

const UNSUPPORTED_MESSAGE = "This browser can't make passkeys.";
const ALREADY_ADDED_MESSAGE = 'This device already holds a passkey for this catalog.';
const WITHOUT_PRF_MESSAGE = "This device's passkeys can't open a catalog, so none was added.";
const ADD_REFUSED_MESSAGE = 'The passkey could not be added. Try again.';
const ADD_FAILED_MESSAGE = "Couldn't add a passkey right now.";

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

/** The text of a failed addition, or null when the person cancelled the browser's prompt. */
const addErrorMessage = (error: unknown): string | null => {
  if (isCeremonyCancelled(error)) return null;
  if (isCeremonyRefusal(error, 'NotSupportedError')) return UNSUPPORTED_MESSAGE;
  // The creation's options exclude the account's passkeys, and the device holds one of them.
  if (isCeremonyRefusal(error, 'InvalidStateError')) return ALREADY_ADDED_MESSAGE;
  return keyChangeMessage(error, ADD_FAILED_MESSAGE, { invalid_request: ADD_REFUSED_MESSAGE });
};

/**
 * The account's passkeys: the list, each with its removal, the addition of one by the name the
 * person gives it, and the end of every sign-in that a passkey opened.
 */
const SettingsPasskeysSection: React.FC = () => {
  const signedInWithPasskey = useUserStore((state) => state.signedInWithPasskey);
  const { data, error, isError, isFetching, refetch } = usePasskeys();
  const { data: account } = useAccount();
  // The server's word once the account is in, and this device's until then.
  const byPasskey = account ? account.signedInBy === 'passkey' : signedInWithPasskey;
  // The server refuses to remove the only key to a catalog.
  const isLastKey = account?.hasToken === false && data?.passkeys.length === 1;
  const { dialogNode, showAlert, showConfirm } = useAppDialog();
  const navigate = useNavigate();
  const [label, setLabel] = useState('');
  const [isAdding, setIsAdding] = useState(false);
  const [addError, setAddError] = useState('');
  const [signInsEnded, setSignInsEnded] = useState(false);
  // Null when the person dismissed the prompt of the confirmation that a passkey's sign-in needs.
  const { mutateAsync: removePasskey, isPending: isRemoving } = useMutation({
    mutationFn: (id: string) =>
      sendConfirmed(byPasskey, (confirmation) => deletePasskey(id, confirmation)),
    onSettled: () => refetch(),
  });
  const { mutateAsync: endSignIns, isPending: isEnding } = useMutation({
    mutationFn: endAllSignIns,
  });
  const supported = isPasskeySupported();

  // Two prompts on some devices: the creation, then the sign-in with the new passkey, whose PRF
  // output seals the catalog's key for it. A passkey's sign-in confirms the addition with a passkey
  // of the catalog first, a third.
  const handleAdd = async (event: React.FormEvent) => {
    event.preventDefault();
    const name = label.trim();
    if (name === '') return;
    setAddError('');
    setSignInsEnded(false);
    setIsAdding(true);
    try {
      const confirmation = byPasskey ? await confirmWithPasskey() : undefined;
      if (confirmation === null) return;
      const options = await readPasskeyOptions();
      const { registration, credentialId } = await createPasskey(options.creation, options.prfSalt);
      const { assertion, prf } = await getAssertion(options.assertion, options.prfSalt, [
        credentialId,
      ]);
      // Nothing to send: the server stored nothing yet.
      if (prf === null) {
        setAddError(WITHOUT_PRF_MESSAGE);
        return;
      }
      await registerPasskey({ label: name, registration, assertion, prf, confirmation });
      setLabel('');
      void refetch();
    } catch (addFailure) {
      setAddError(addErrorMessage(addFailure) ?? '');
    } finally {
      setIsAdding(false);
    }
  };

  const handleRemove = async (id: string) => {
    const confirmed = await showConfirm({
      title: 'Remove this passkey?',
      message: withConfirmationNote(
        "It won't open the catalog any more. Devices already signed in with it stay signed in until they sign out.",
        byPasskey,
      ),
      variant: 'danger',
      confirmLabel: 'Remove',
    });
    if (!confirmed) return;
    try {
      await removePasskey(id);
    } catch (removeFailure) {
      // Gone already, which is what the person asked for: the list reads again.
      if (removeFailure instanceof ApiRequestError && removeFailure.code === 'not_found') return;
      void showAlert({
        title: 'Remove failed',
        message: keyChangeMessage(
          removeFailure,
          'The passkey could not be removed. Please try again.',
        ),
        variant: 'danger',
      });
    }
  };

  const handleSignOutEverywhere = async () => {
    const confirmed = await showConfirm({
      title: 'Sign out everywhere?',
      message: `Every device signed in with a passkey is signed out, this one too if it is.${account?.hasToken ? ' The token keeps working.' : ''}`,
      variant: 'danger',
      confirmLabel: 'Sign out everywhere',
    });
    if (!confirmed) return;
    try {
      await endSignIns();
    } catch (endFailure) {
      void showAlert({
        title: 'Sign out failed',
        message: userMessage(endFailure, 'The devices could not be signed out. Please try again.'),
        variant: 'danger',
      });
      return;
    }
    if (signedInWithPasskey) {
      // This device's sign-in ended with the others. The URL goes to the home page, so that the
      // catalog opens there next time.
      closeCatalog();
      navigate(routes.home);
      return;
    }
    setSignInsEnded(true);
  };

  return (
    <div data-test-id="settings-passkeys-section" className="flex flex-col gap-4">
      <p className="text-sm text-muted-foreground">
        A passkey signs you in with your device's unlock and syncs through your password manager.
      </p>

      {data ? (
        data.passkeys.length === 0 ? (
          <p data-test-id="settings-passkeys-empty" className="text-sm text-muted-foreground">
            No passkeys yet.
          </p>
        ) : (
          <ul
            data-test-id="settings-passkeys-list"
            className="divide-y divide-border border-y border-border"
          >
            {data.passkeys.map((passkey) => (
              <li
                key={passkey.id}
                data-test-id="settings-passkey"
                className="flex items-center gap-3 py-2.5"
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate" data-test-id="settings-passkey-label">
                    {passkey.label}
                  </p>
                  <p className="text-sm text-muted-foreground">
                    Added {dateFormat.format(passkey.createdAt)}
                    {' · '}
                    {passkey.lastUsedAt === null
                      ? 'Not used yet'
                      : `Last used ${dateFormat.format(passkey.lastUsedAt)}`}
                  </p>
                </div>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={isRemoving || isLastKey}
                  onClick={() => void handleRemove(passkey.id)}
                  aria-label={`Remove ${passkey.label}`}
                  data-test-id="settings-passkey-remove-button"
                >
                  Remove
                </Button>
              </li>
            ))}
          </ul>
        )
      ) : isError && !isFetching ? (
        <LoadError
          error={error}
          message="Couldn't load the passkeys."
          onRetry={() => void refetch()}
          testId="settings-passkeys-error"
        />
      ) : (
        <div role="status" className="h-5 w-56 animate-pulse rounded-full bg-muted">
          <span className="sr-only">Loading…</span>
        </div>
      )}
      {isLastKey && (
        <p className="text-sm text-muted-foreground" data-test-id="settings-passkeys-last-key-note">
          The only key to this catalog. Make a backup token before removing it.
        </p>
      )}

      {supported ? (
        <form
          data-test-id="settings-passkey-add-form"
          className="flex flex-col gap-3"
          onSubmit={(event) => void handleAdd(event)}
        >
          <div className="flex items-end gap-3">
            <div className="min-w-0 flex-1">
              <TextField
                label="Name"
                value={label}
                onChange={setLabel}
                placeholder="This Mac"
                maxLength={MAX_LABEL_LENGTH}
                autoComplete="off"
                disabled={isAdding}
                testId="settings-passkey-name-input"
              />
            </div>
            {/* As tall as the field's input, so that the button sits in its middle. */}
            <div className="flex h-12 items-center">
              <Button
                type="submit"
                variant="heather"
                size="sm"
                disabled={isAdding || label.trim() === ''}
                data-test-id="settings-passkey-add-button"
              >
                {isAdding ? 'Adding…' : 'Add a passkey'}
              </Button>
            </div>
          </div>
          {addError && (
            <p
              role="alert"
              className="text-sm text-destructive"
              data-test-id="settings-passkey-add-error"
            >
              {addError}
            </p>
          )}
        </form>
      ) : (
        <p className="text-sm text-muted-foreground" data-test-id="settings-passkeys-unsupported">
          {UNSUPPORTED_MESSAGE}
        </p>
      )}

      <div className="flex flex-col gap-3">
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="self-start"
          disabled={isEnding}
          onClick={() => void handleSignOutEverywhere()}
          data-test-id="settings-sign-out-everywhere-button"
        >
          Sign out everywhere
        </Button>
        {signInsEnded && (
          <p
            role="status"
            className="text-sm text-muted-foreground"
            data-test-id="settings-sign-out-everywhere-status"
          >
            Every device that a passkey signed in is signed out.
          </p>
        )}
      </div>
      {dialogNode}
    </div>
  );
};

export default SettingsPasskeysSection;
