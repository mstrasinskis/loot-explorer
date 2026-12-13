import type React from 'react';
import { useState } from 'react';
import { ApiRequestError } from '../../api/errors';
import LoadError from '../../components/app/LoadError';
import { TextField } from '../../components/fields/TextField';
import { Button } from '../../components/ui/button';
import AddDevice from './AddDevice';
import { deviceLabel } from './deviceLabel';
import {
  deletePasskey,
  type PasskeyResponse,
  readPasskeyOptions,
  registerPasskey,
  usePasskeys,
} from './passkeysApi';
import { confirmationMessage, usePasskeyConfirmation } from './usePasskeyConfirmation';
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
const LAST_PASSKEY_MESSAGE =
  "The catalog's last passkey stays, or nothing would sign in. Add another one first.";

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

/** The text of a failed addition, or null when the person dismissed the browser's prompt. */
const addFailureMessage = (failure: unknown): string | null => {
  if (isCeremonyCancelled(failure)) return null;
  if (isCeremonyRefusal(failure, 'NotSupportedError')) return UNSUPPORTED_MESSAGE;
  // The creation's options exclude the account's passkeys, and the device holds one of them.
  if (isCeremonyRefusal(failure, 'InvalidStateError')) return ALREADY_ADDED_MESSAGE;
  return confirmationMessage(failure, ADD_FAILED_MESSAGE, {
    invalid_request: ADD_REFUSED_MESSAGE,
  });
};

/**
 * Whether every passkey of the account stays on one device: a single passkey whose authenticator
 * syncs it nowhere. Two never share an authenticator, whose creation excludes the account's.
 */
const staysOnOneDevice = (passkeys: PasskeyResponse[]): boolean =>
  passkeys.length === 1 && !passkeys[0].backedUp;

/**
 * The account's passkeys: the list, each with the days it was added and used and whether it
 * syncs, the removal of each but the last, the addition of one by the name the person gives it,
 * and *Add a device*. A passkey of the account confirms each change.
 */
const SettingsPasskeysSection: React.FC = () => {
  const { data, error, isError, isFetching, refetch } = usePasskeys();
  const { confirmWithPasskey, confirmationDialogNode } = usePasskeyConfirmation();
  const [label, setLabel] = useState('');
  const supported = isPasskeySupported();

  // Two presses, because a browser may give one prompt per press: the confirmation by a passkey
  // of the account, then the new passkey.
  const handleAdd = async (event: React.FormEvent) => {
    event.preventDefault();
    const name = label.trim();
    if (name === '') return;
    const added = await confirmWithPasskey({
      title: 'Add a passkey?',
      message: `First confirm with a passkey of this catalog. Then make the passkey "${name}".`,
      confirmLabel: 'Confirm',
      nextStep: {
        message: `Confirmed. Now make the passkey "${name}" with this device's unlock, or with the phone or security key that will hold it.`,
        confirmLabel: 'Make the passkey',
      },
      run: async (confirmation) => {
        const registration = await createPasskey((await readPasskeyOptions()).creation);
        await registerPasskey({ confirmation, label: name, registration });
      },
      failureMessage: addFailureMessage,
    });
    if (!added) return;
    setLabel('');
    void refetch();
  };

  const handleRemove = async (passkey: PasskeyResponse) => {
    const removed = await confirmWithPasskey({
      title: 'Remove this passkey?',
      message: `"${passkey.label}" won't sign in any more. Devices already signed in with it stay signed in until they sign out. Confirm with a passkey of this catalog.`,
      variant: 'danger',
      confirmLabel: 'Remove',
      run: async (confirmation) => {
        try {
          await deletePasskey(passkey.id, confirmation);
        } catch (failure) {
          // Gone already, which is what the person asked for.
          if (failure instanceof ApiRequestError && failure.code === 'not_found') return;
          throw failure;
        }
      },
      failureMessage: (failure) =>
        confirmationMessage(failure, 'The passkey could not be removed. Please try again.', {
          last_passkey: LAST_PASSKEY_MESSAGE,
        }),
    });
    if (removed) void refetch();
  };

  return (
    <div data-test-id="settings-passkeys-section" className="flex flex-col gap-4">
      <p className="text-sm text-muted-foreground">
        A passkey signs you in with your device's unlock. Your password manager can sync it to your
        other devices.
      </p>

      {data ? (
        <>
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
                  <p className="text-sm text-muted-foreground" data-test-id="settings-passkey-sync">
                    {passkey.backedUp ? 'Syncs' : 'Stays on one device'}
                  </p>
                </div>
                {data.passkeys.length > 1 && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => void handleRemove(passkey)}
                    aria-label={`Remove ${passkey.label}`}
                    data-test-id="settings-passkey-remove-button"
                  >
                    Remove
                  </Button>
                )}
              </li>
            ))}
          </ul>
          {staysOnOneDevice(data.passkeys) && (
            <p className="text-sm" data-test-id="settings-passkeys-second-notice">
              Your only passkey stays on one device. Add a second one, on another device or a
              security key, so that losing this one doesn't lock you out.
            </p>
          )}
        </>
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
              placeholder={deviceLabel()}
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
      <AddDevice />
      {confirmationDialogNode}
    </div>
  );
};

export default SettingsPasskeysSection;
