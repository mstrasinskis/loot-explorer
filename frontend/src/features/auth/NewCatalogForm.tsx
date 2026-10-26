import type React from 'react';
import { useState } from 'react';
import { storeSignIn } from './authState';
import { userMessage } from '../../api/errors';
import { TextField } from '../../components/fields/TextField';
import { Button } from '../../components/ui/button';
import { createAccountWithPasskey, readPasskeyCreationOptions } from './accountApi';
import StartLayout from './StartLayout';
import { CREATE_FAILED_MESSAGE, useCatalogCreation } from './useCatalogCreation';
import { createPasskey, getAssertion, isCeremonyCancelled, isCeremonyRefusal } from './webauthn';

// The API's limit of a passkey's name.
const MAX_LABEL_LENGTH = 40;

const WITHOUT_PRF_MESSAGE =
  "This device's passkeys can't open a catalog. Create it with a token instead.";
const ALREADY_HELD_MESSAGE = 'This device already holds a passkey for a catalog.';
const PASSKEY_REFUSED_MESSAGE = 'The passkey could not be made. Try again.';

/** The text of a failed creation with a passkey, or null when the person dismissed the prompt. */
const passkeyFailureMessage = (failure: unknown): string | null => {
  if (isCeremonyCancelled(failure)) return null;
  if (isCeremonyRefusal(failure, 'InvalidStateError')) return ALREADY_HELD_MESSAGE;
  return userMessage(failure, CREATE_FAILED_MESSAGE, { invalid_request: PASSKEY_REFUSED_MESSAGE });
};

/**
 * The step "Your new catalog": the creation with this device's passkey, named by the person, or
 * with a token instead.
 */
const NewCatalogForm: React.FC<{ onBack: () => void }> = ({ onBack }) => {
  const [label, setLabel] = useState('This device');
  const { creating, error, signupPasswordField, create, createWithToken } = useCatalogCreation();
  const name = label.trim();

  // Two prompts on some devices: the creation, then the sign-in with the new passkey, whose PRF
  // output seals the catalog's key for it.
  const createWithPasskey = () =>
    create(
      'passkey',
      async (signupPassword) => {
        const options = await readPasskeyCreationOptions(signupPassword);
        const { registration, credentialId } = await createPasskey(
          options.creation,
          options.prfSalt,
        );
        const { assertion, prf } = await getAssertion(options.assertion, options.prfSalt, [
          credentialId,
        ]);
        // Nothing to send: the server stored nothing yet.
        if (prf === null) return WITHOUT_PRF_MESSAGE;
        const { secret } = await createAccountWithPasskey({
          label: name,
          registration,
          assertion,
          prf,
          signupPassword,
        });
        // The catalog opens once the secret is stored.
        storeSignIn(secret);
        return undefined;
      },
      passkeyFailureMessage,
    );

  return (
    <StartLayout>
      <form
        data-test-id="account-new-catalog-form"
        className="flex flex-col gap-6"
        onSubmit={(event) => {
          event.preventDefault();
          if (name !== '') void createWithPasskey();
        }}
      >
        <div>
          <h2 className="font-heading text-2xl font-medium">Your new catalog</h2>
          <p className="mt-2 text-muted-foreground">
            This device's passkey becomes the key to your catalog, with the device's unlock, and
            syncs through your password manager. Settings adds a backup token and more passkeys
            later.
          </p>
        </div>
        <TextField
          label="Name of this device"
          value={label}
          onChange={setLabel}
          maxLength={MAX_LABEL_LENGTH}
          autoComplete="off"
          disabled={creating !== null}
          testId="account-device-name-input"
        />
        {signupPasswordField}
        <div className="flex flex-col gap-3">
          <Button
            type="submit"
            variant="heather"
            disabled={creating !== null || name === ''}
            data-test-id="account-create-passkey-button"
          >
            {creating === 'passkey' ? 'Creating…' : 'Create with a passkey'}
          </Button>
          <Button
            type="button"
            variant="outline"
            onClick={() => void createWithToken()}
            disabled={creating !== null}
            data-test-id="account-create-token-button"
          >
            {creating === 'token' ? 'Creating…' : 'Create with a token instead'}
          </Button>
          <Button
            type="button"
            variant="ghost"
            onClick={onBack}
            disabled={creating !== null}
            data-test-id="account-new-catalog-back-button"
          >
            Back
          </Button>
        </div>
        {error && (
          <p
            role="alert"
            className="text-sm text-destructive"
            data-test-id="account-new-catalog-error"
          >
            {error}
          </p>
        )}
      </form>
    </StartLayout>
  );
};

export default NewCatalogForm;
