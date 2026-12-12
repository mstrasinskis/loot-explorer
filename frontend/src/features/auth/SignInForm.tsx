import type React from 'react';
import { useState } from 'react';
import { storeSignIn } from './authState';
import { userMessage } from '../../api/errors';
import { TextField } from '../../components/fields/TextField';
import { Button } from '../../components/ui/button';
import { type SignInResponse, signInWithPassword } from './accountApi';
import { readSignInOptions, signInWithPasskey } from './passkeysApi';
import { MAX_NAME_LENGTH, MAX_PASSWORD_LENGTH, TOO_MANY_GUESSES_MESSAGE } from './passwords';
import { getAssertion, isCeremonyCancelled, isPasskeySupported } from './webauthn';

const WRONG_CREDENTIALS_MESSAGE = "The name or the password isn't right.";
const SIGN_IN_FAILED_MESSAGE = "Couldn't sign in right now. Try again later.";
const PASSKEY_FAILED_MESSAGE = "Couldn't sign in with a passkey right now.";
const PASSKEY_UNKNOWN_MESSAGE =
  "The server doesn't know this passkey. Sign in with your password, and check the passkeys in Settings.";
const PASSKEY_EXPIRED_MESSAGE = 'The sign-in timed out. Try again.';

type SignInFormProps = {
  onCreate: () => void;
  onForgot: () => void;
  onUseCode: () => void;
};

/**
 * *Sign in*: the catalog's name and password, or beside them a passkey of the site, which the
 * browser lists, *Forgot your password?* and *Use a code*. The catalog opens once the sign-in is
 * stored.
 */
const SignInForm: React.FC<SignInFormProps> = ({ onCreate, onForgot, onUseCode }) => {
  const [name, setName] = useState('');
  const [password, setPassword] = useState('');
  const [signingIn, setSigningIn] = useState<'password' | 'passkey' | null>(null);
  const [error, setError] = useState('');
  const passkeySupported = isPasskeySupported();

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (name.trim() === '' || password === '') return;
    setError('');
    setSigningIn('password');
    let signIn: SignInResponse;
    try {
      signIn = await signInWithPassword({ name: name.trim(), password });
    } catch (failure) {
      setError(
        userMessage(failure, SIGN_IN_FAILED_MESSAGE, {
          unauthorized: WRONG_CREDENTIALS_MESSAGE,
          // A name that the server refuses is no catalog's name.
          invalid_request: WRONG_CREDENTIALS_MESSAGE,
          rate_limited: TOO_MANY_GUESSES_MESSAGE,
        }),
      );
      setSigningIn(null);
      return;
    }
    storeSignIn(signIn);
  };

  const handlePasskeySignIn = async () => {
    setError('');
    setSigningIn('passkey');
    let signIn: SignInResponse;
    try {
      const options = await readSignInOptions();
      const assertion = await getAssertion(options.request);
      signIn = await signInWithPasskey({ assertion });
    } catch (failure) {
      setSigningIn(null);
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

  const isBusy = signingIn !== null;

  return (
    <form
      data-test-id="account-sign-in-form"
      className="flex flex-col gap-6"
      onSubmit={(event) => void handleSubmit(event)}
    >
      <div>
        <h2 className="font-heading text-2xl font-medium">Sign in</h2>
        <p className="mt-2 text-muted-foreground">
          Your catalog lives on this Loot Explorer server. Sign in with its name and password.
        </p>
      </div>
      <TextField
        label="Name"
        value={name}
        onChange={setName}
        autoComplete="username"
        maxLength={MAX_NAME_LENGTH}
        disabled={isBusy}
        testId="account-sign-in-name-input"
      />
      <TextField
        label="Password"
        type="password"
        value={password}
        onChange={setPassword}
        autoComplete="current-password"
        maxLength={MAX_PASSWORD_LENGTH}
        disabled={isBusy}
        testId="account-sign-in-password-input"
      />
      <div className="flex flex-col gap-3">
        <Button
          type="submit"
          variant="heather"
          disabled={isBusy || name.trim() === '' || password === ''}
          data-test-id="account-sign-in-button"
        >
          {signingIn === 'password' ? 'Signing in…' : 'Sign in'}
        </Button>
        {passkeySupported && (
          <Button
            type="button"
            variant="outline"
            onClick={() => void handlePasskeySignIn()}
            disabled={isBusy}
            data-test-id="account-passkey-button"
          >
            {signingIn === 'passkey' ? 'Signing in…' : 'Sign in with a passkey'}
          </Button>
        )}
        <Button
          type="button"
          variant="ghost"
          onClick={onForgot}
          disabled={isBusy}
          data-test-id="account-forgot-password-button"
        >
          Forgot your password?
        </Button>
        <Button
          type="button"
          variant="ghost"
          onClick={onUseCode}
          disabled={isBusy}
          data-test-id="account-use-code-button"
        >
          Use a code
        </Button>
      </div>
      {error && (
        <p role="alert" className="text-sm text-destructive" data-test-id="account-sign-in-error">
          {error}
        </p>
      )}
      <div className="flex flex-col gap-3 border-t border-border pt-6">
        <p className="text-sm text-muted-foreground">No catalog on this server yet?</p>
        <Button
          type="button"
          variant="outline"
          onClick={onCreate}
          disabled={isBusy}
          data-test-id="account-create-button"
        >
          Create a new catalog
        </Button>
      </div>
    </form>
  );
};

export default SignInForm;
