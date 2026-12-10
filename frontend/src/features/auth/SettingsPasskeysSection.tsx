import type React from 'react';
import { useState } from 'react';
import { ApiRequestError } from '../../api/errors';
import LoadError from '../../components/app/LoadError';
import { TextField } from '../../components/fields/TextField';
import { Button } from '../../components/ui/button';
import { deletePasskey, readPasskeyOptions, registerPasskey, usePasskeys } from './passkeysApi';
import { confirmedChangeMessage } from './passwords';
import { usePasswordDialog } from './usePasswordDialog';
import {
  createPasskey,
  isCeremonyCancelled,
  isCeremonyRefusal,
  isPasskeySupported,
} from './webauthn';

// The API's limit of a passkey's name.
const MAX_LABEL_LENGTH = 40;

const UNSUPPORTED_MESSAGE = "This browser can't make passkeys.";
const ALREADY_ADDED_MESSAGE = 'This device already holds a passkey for this catalog.';
const ADD_REFUSED_MESSAGE = 'The passkey could not be added. Try again.';
const ADD_FAILED_MESSAGE = "Couldn't add a passkey right now.";

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

/** The text of a failed addition, or null when the person dismissed the browser's prompt. */
const addFailureMessage = (failure: unknown): string | null => {
  if (isCeremonyCancelled(failure)) return null;
  if (isCeremonyRefusal(failure, 'NotSupportedError')) return UNSUPPORTED_MESSAGE;
  // The creation's options exclude the account's passkeys, and the device holds one of them.
  if (isCeremonyRefusal(failure, 'InvalidStateError')) return ALREADY_ADDED_MESSAGE;
  return confirmedChangeMessage(failure, ADD_FAILED_MESSAGE, {
    invalid_request: ADD_REFUSED_MESSAGE,
  });
};

const isAboutThePassword = (failure: unknown): boolean =>
  failure instanceof ApiRequestError &&
  (failure.code === 'invalid_password' || failure.code === 'rate_limited');

/**
 * The account's passkeys: the list, each with its removal, and the addition of one by the name
 * the person gives it. The catalog's password confirms both.
 */
const SettingsPasskeysSection: React.FC = () => {
  const { data, error, isError, isFetching, refetch } = usePasskeys();
  const { confirmWithPassword, passwordDialogNode } = usePasswordDialog();
  const [label, setLabel] = useState('');
  const supported = isPasskeySupported();

  // The password first, then the browser's prompt. A wrong password sends the same passkey again
  // with the next try, because the server checks the password before it spends the challenge.
  const handleAdd = async (event: React.FormEvent) => {
    event.preventDefault();
    const name = label.trim();
    if (name === '') return;
    let registration: Record<string, unknown> | null = null;
    const added = await confirmWithPassword({
      title: 'Add a passkey?',
      message: `Enter your password, then make the passkey "${name}" with this device's unlock.`,
      confirmLabel: 'Add a passkey',
      run: async (password) => {
        if (registration === null) {
          registration = await createPasskey((await readPasskeyOptions()).creation);
        }
        try {
          await registerPasskey({ label: name, registration, password });
        } catch (failure) {
          // Any other failure spent the challenge, or the passkey can't be added.
          if (!isAboutThePassword(failure)) registration = null;
          throw failure;
        }
      },
      failureMessage: addFailureMessage,
    });
    if (!added) return;
    setLabel('');
    void refetch();
  };

  const handleRemove = async (id: string) => {
    const removed = await confirmWithPassword({
      title: 'Remove this passkey?',
      message:
        "It won't sign in any more. Devices already signed in with it stay signed in until they sign out. Enter your password to confirm.",
      variant: 'danger',
      confirmLabel: 'Remove',
      run: async (password) => {
        try {
          await deletePasskey(id, password);
        } catch (failure) {
          // Gone already, which is what the person asked for.
          if (failure instanceof ApiRequestError && failure.code === 'not_found') return;
          throw failure;
        }
      },
      failureMessage: (failure) =>
        confirmedChangeMessage(failure, 'The passkey could not be removed. Please try again.'),
    });
    if (removed) void refetch();
  };

  return (
    <div data-test-id="settings-passkeys-section" className="flex flex-col gap-4">
      <p className="text-sm text-muted-foreground">
        A passkey signs you in with your device's unlock instead of the password, and syncs through
        your password manager. If you forget the password, a passkey sets a new one on the sign-in
        screen.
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

      {supported ? (
        <form
          data-test-id="settings-passkey-add-form"
          className="flex items-end gap-3"
          onSubmit={(event) => void handleAdd(event)}
        >
          <div className="min-w-0 flex-1">
            <TextField
              label="Name"
              value={label}
              onChange={setLabel}
              placeholder="This Mac"
              maxLength={MAX_LABEL_LENGTH}
              autoComplete="off"
              testId="settings-passkey-name-input"
            />
          </div>
          {/* As tall as the field's input, so that the button sits in its middle. */}
          <div className="flex h-12 items-center">
            <Button
              type="submit"
              variant="heather"
              size="sm"
              disabled={label.trim() === ''}
              data-test-id="settings-passkey-add-button"
            >
              Add a passkey
            </Button>
          </div>
        </form>
      ) : (
        <p className="text-sm text-muted-foreground" data-test-id="settings-passkeys-unsupported">
          {UNSUPPORTED_MESSAGE}
        </p>
      )}
      {passwordDialogNode}
    </div>
  );
};

export default SettingsPasskeysSection;
