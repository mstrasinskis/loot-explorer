import type React from 'react';
import { useState } from 'react';
import { storeSignIn } from './authState';
import { userMessage } from '../../api/errors';
import { TextField } from '../../components/fields/TextField';
import { Button } from '../../components/ui/button';
import type { SignInResponse } from './accountApi';
import { deviceLabel } from './deviceLabel';
import { readCodeSignInOptions, signInWithCode } from './passkeysApi';
import { MAX_NAME_LENGTH } from './names';
import {
  createPasskey,
  isCeremonyCancelled,
  isCeremonyRefusal,
  isPasskeySupported,
} from './webauthn';

// The API's limit of a code as a person types it, with the spaces or hyphens between its groups.
const MAX_CODE_LENGTH = 40;

const SIGN_IN_FAILED_MESSAGE = "Couldn't sign in with the code right now. Try again later.";
const WRONG_CODE_MESSAGE =
  "The name or the code isn't right, or the code has expired. Get a new one from Add a device in Settings on a device that's signed in, or from whoever runs this server.";
const PASSKEY_EXPIRED_MESSAGE = 'The passkey prompt timed out. Try again.';
const ALREADY_HERE_MESSAGE =
  'This device already holds a passkey for this catalog. Go back and sign in with it.';

/**
 * *Use a code*: the catalog's name and a one-time code, from *Add a device* in Settings on a
 * device that is signed in, or a recovery code that whoever runs the server printed, then the
 * device's prompt, which makes a passkey of this device. The catalog opens with this device
 * signed in, and a recovery code signs every other device out (ADR-0043).
 */
const UseCodeForm: React.FC<{ onSignIn: () => void }> = ({ onSignIn }) => {
  const [name, setName] = useState('');
  const [code, setCode] = useState('');
  const [error, setError] = useState('');
  const [signingIn, setSigningIn] = useState(false);
  const passkeySupported = isPasskeySupported();

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (name.trim() === '' || code.trim() === '') return;
    setError('');
    setSigningIn(true);
    let signIn: SignInResponse;
    try {
      const options = await readCodeSignInOptions({ name: name.trim(), code: code.trim() });
      const registration = await createPasskey(options.creation);
      signIn = await signInWithCode({ label: deviceLabel(), registration });
    } catch (failure) {
      setSigningIn(false);
      if (isCeremonyRefusal(failure, 'InvalidStateError')) {
        setError(ALREADY_HERE_MESSAGE);
      } else if (!isCeremonyCancelled(failure)) {
        // A dismissed prompt leaves the form as it was, and the code unspent.
        setError(
          userMessage(failure, SIGN_IN_FAILED_MESSAGE, {
            unauthorized: WRONG_CODE_MESSAGE,
            invalid_request: PASSKEY_EXPIRED_MESSAGE,
          }),
        );
      }
      return;
    }
    storeSignIn(signIn);
  };

  return (
    <form
      data-test-id="account-code-form"
      className="flex flex-col gap-6"
      onSubmit={(event) => void handleSubmit(event)}
    >
      <div>
        <h2 className="font-heading text-2xl font-medium">Use a code</h2>
        <p className="mt-2 text-muted-foreground">
          {passkeySupported
            ? "Type the name of your catalog and its code, from Add a device in Settings on a device that's signed in, or from whoever runs this server. This device then makes a passkey of its own and signs in. A code from whoever runs the server also signs every other device out."
            : "This browser can't make a passkey here, which a code needs. Open the app at its HTTPS address, or try a browser that can."}
        </p>
      </div>
      {passkeySupported && (
        <>
          <TextField
            label="Name"
            value={name}
            onChange={setName}
            autoComplete="username"
            maxLength={MAX_NAME_LENGTH}
            autoFocus
            disabled={signingIn}
            testId="account-code-name-input"
          />
          <TextField
            label="Code"
            description="Sixteen letters and digits, such as 7KQ2-M9XD-4TWB-PH3R."
            value={code}
            onChange={setCode}
            autoComplete="one-time-code"
            maxLength={MAX_CODE_LENGTH}
            disabled={signingIn}
            testId="account-code-input"
          />
        </>
      )}
      <div className="flex flex-col gap-3">
        {passkeySupported && (
          <Button
            type="submit"
            variant="heather"
            disabled={signingIn || name.trim() === '' || code.trim() === ''}
            data-test-id="account-code-button"
          >
            {signingIn ? 'Signing in…' : 'Sign in with the code'}
          </Button>
        )}
        <Button
          type="button"
          variant="ghost"
          onClick={onSignIn}
          disabled={signingIn}
          data-test-id="account-code-back-button"
        >
          Back to sign in
        </Button>
      </div>
      {error && (
        <p role="alert" className="text-sm text-destructive" data-test-id="account-code-error">
          {error}
        </p>
      )}
    </form>
  );
};

export default UseCodeForm;
