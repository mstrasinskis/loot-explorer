import type React from 'react';
import { useState } from 'react';
import { storeSignIn } from './authState';
import { userMessage } from '../../api/errors';
import { Button } from '../../components/ui/button';
import type { SignInResponse } from './accountApi';
import { readSignInOptions, signInWithPasskey } from './passkeysApi';
import { getAssertion, isCeremonyCancelled, isPasskeySupported } from './webauthn';

const PASSKEY_FAILED_MESSAGE = "Couldn't sign in with a passkey right now. Try again later.";
const PASSKEY_UNKNOWN_MESSAGE =
  "This server doesn't know this passkey. Use a code from Settings on a device that's signed in, or from whoever runs this server.";
const PASSKEY_EXPIRED_MESSAGE = 'The sign-in timed out. Try again.';
const UNSUPPORTED_MESSAGE =
  "This browser can't use passkeys, which sign you in to Loot Explorer. Try another browser, or another device.";

type SignInFormProps = {
  onCreate: () => void;
  onUseCode: () => void;
};

/**
 * *Sign in with a passkey* of the site, which the browser lists, *Use a code* for a device
 * without one, and *Create a new catalog*. The catalog opens once the sign-in is stored.
 */
const SignInForm: React.FC<SignInFormProps> = ({ onCreate, onUseCode }) => {
  const [signingIn, setSigningIn] = useState(false);
  const [error, setError] = useState('');
  const passkeySupported = isPasskeySupported();

  const handlePasskeySignIn = async () => {
    setError('');
    setSigningIn(true);
    let signIn: SignInResponse;
    try {
      const options = await readSignInOptions();
      const assertion = await getAssertion(options.request);
      signIn = await signInWithPasskey({ assertion });
    } catch (failure) {
      setSigningIn(false);
      // A dismissed prompt leaves the screen as it was.
      if (!isCeremonyCancelled(failure)) {
        setError(
          userMessage(failure, PASSKEY_FAILED_MESSAGE, {
            unauthorized: PASSKEY_UNKNOWN_MESSAGE,
            invalid_request: PASSKEY_EXPIRED_MESSAGE,
          }),
        );
      }
      return;
    }
    storeSignIn(signIn);
  };

  return (
    <div data-test-id="account-sign-in-form" className="flex flex-col gap-6">
      <div>
        <h2 className="font-heading text-2xl font-medium">Sign in</h2>
        <p className="mt-2 text-muted-foreground">
          {passkeySupported
            ? 'Your catalog lives on this Loot Explorer server. Sign in with its passkey, which unlocks with your device.'
            : UNSUPPORTED_MESSAGE}
        </p>
      </div>
      {passkeySupported && (
        <div className="flex flex-col gap-3">
          <Button
            type="button"
            variant="heather"
            onClick={() => void handlePasskeySignIn()}
            disabled={signingIn}
            data-test-id="account-passkey-button"
          >
            {signingIn ? 'Signing in…' : 'Sign in with a passkey'}
          </Button>
          <Button
            type="button"
            variant="ghost"
            onClick={onUseCode}
            disabled={signingIn}
            data-test-id="account-use-code-button"
          >
            Use a code
          </Button>
        </div>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive" data-test-id="account-sign-in-error">
          {error}
        </p>
      )}
      {passkeySupported && (
        <div className="flex flex-col gap-3 border-t border-border pt-6">
          <p className="text-sm text-muted-foreground">No catalog on this server yet?</p>
          <Button
            type="button"
            variant="outline"
            onClick={onCreate}
            disabled={signingIn}
            data-test-id="account-create-button"
          >
            Create a new catalog
          </Button>
        </div>
      )}
    </div>
  );
};

export default SignInForm;
