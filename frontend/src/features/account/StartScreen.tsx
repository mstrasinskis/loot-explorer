import type React from 'react';
import { useState } from 'react';
import { storeNewAccount, storeSignIn } from '../../api/authState';
import { ApiRequestError, userMessage } from '../../api/errors';
import { TextField } from '../../components/fields/TextField';
import { Alert, AlertDescription, AlertTitle } from '../../components/ui/alert';
import { Button } from '../../components/ui/button';
import { useUserStore } from '../../store';
import { readSignInOptions, signInWithPasskey } from '../passkeys/passkeysApi';
import { getAssertion, isCeremonyCancelled, isPasskeySupported } from '../passkeys/webauthn';
import { type CreateAccountResponse, createAccount } from './accountApi';
import StartLayout from './StartLayout';
import TokenSignInForm from './TokenSignInForm';

const CREATE_FAILED_MESSAGE = "Couldn't create a catalog right now. Try again later.";
const SIGNUP_PASSWORD_MISSING_MESSAGE = 'Enter the sign-up password.';
const SIGNUP_PASSWORD_WRONG_MESSAGE =
  "This isn't the server's sign-up password. Check it and try again.";
const PASSKEY_FAILED_MESSAGE = "Couldn't sign in with a passkey right now.";
const PASSKEY_UNKNOWN_MESSAGE =
  "The server doesn't know this passkey, or it can't open the catalog here. Check the passkeys in Settings on a device where it works, or use the token.";
const PASSKEY_EXPIRED_MESSAGE = 'The sign-in timed out. Try again.';
const PASSKEY_WITHOUT_PRF_MESSAGE =
  "This browser's passkeys can't open a catalog. Enter the token here, or use another browser.";

type StartScreenProps = {
  // The stored token that the server rejected, or null when no token is stored.
  rejectedToken: string | null;
};

const StartScreen: React.FC<StartScreenProps> = ({ rejectedToken }) => {
  const signedInWithPasskey = useUserStore((state) => state.signedInWithPasskey);
  // A passkey's sign-in that the server rejected has expired or was ended. Its secret is no token
  // to check, so the screen offers the passkey again rather than the token's field.
  const signInExpired = rejectedToken !== null && signedInWithPasskey;
  const [view, setView] = useState<'choice' | 'token'>(
    rejectedToken === null || signInExpired ? 'choice' : 'token',
  );
  const [isCreating, setIsCreating] = useState(false);
  const [createError, setCreateError] = useState('');
  // The field appears once the server asks for its sign-up password. A server without one never
  // asks.
  const [needsSignupPassword, setNeedsSignupPassword] = useState(false);
  const [signupPassword, setSignupPassword] = useState('');
  const [signupPasswordError, setSignupPasswordError] = useState('');
  const [isSigningIn, setIsSigningIn] = useState(false);
  const [signInError, setSignInError] = useState('');

  const handleCreate = async () => {
    const password = signupPassword.trim();
    if (needsSignupPassword && password === '') {
      setSignupPasswordError(SIGNUP_PASSWORD_MISSING_MESSAGE);
      return;
    }

    setCreateError('');
    setSignInError('');
    setSignupPasswordError('');
    setIsCreating(true);
    let account: CreateAccountResponse;
    try {
      account = await createAccount(needsSignupPassword ? password : undefined);
    } catch (error) {
      setIsCreating(false);
      if (error instanceof ApiRequestError && error.code === 'invalid_signup_password') {
        // The first refusal only asks for the password, because none was sent.
        if (needsSignupPassword) setSignupPasswordError(SIGNUP_PASSWORD_WRONG_MESSAGE);
        setNeedsSignupPassword(true);
        return;
      }
      setCreateError(userMessage(error, CREATE_FAILED_MESSAGE));
      return;
    }
    storeNewAccount(account);
  };

  const handlePasskeySignIn = async () => {
    setCreateError('');
    setSignInError('');
    setIsSigningIn(true);
    let secret: string;
    try {
      const options = await readSignInOptions();
      const { assertion, prf } = await getAssertion(options.request, options.prfSalt);
      if (prf === null) {
        setSignInError(PASSKEY_WITHOUT_PRF_MESSAGE);
        setIsSigningIn(false);
        return;
      }
      ({ secret } = await signInWithPasskey({ assertion, prf }));
    } catch (error) {
      setIsSigningIn(false);
      if (!isCeremonyCancelled(error)) {
        setSignInError(
          userMessage(error, PASSKEY_FAILED_MESSAGE, {
            unauthorized: PASSKEY_UNKNOWN_MESSAGE,
            invalid_request: PASSKEY_EXPIRED_MESSAGE,
          }),
        );
      }
      return;
    }
    // The catalog opens once the secret is stored.
    storeSignIn(secret);
  };

  const isBusy = isCreating || isSigningIn;

  return (
    <StartLayout>
      {signInExpired ? (
        <Alert data-test-id="account-rejected-notice">
          <AlertTitle>Your sign-in expired</AlertTitle>
          <AlertDescription>Sign in again with your passkey, or enter the token.</AlertDescription>
        </Alert>
      ) : (
        rejectedToken !== null && (
          <Alert data-test-id="account-rejected-notice">
            <AlertTitle>Your token was not accepted</AlertTitle>
            <AlertDescription>
              The Minifull server doesn't know the saved token. Check it below, or create a new
              catalog.
            </AlertDescription>
          </Alert>
        )
      )}

      {view === 'token' ? (
        <TokenSignInForm
          initialToken={signInExpired ? '' : (rejectedToken ?? '')}
          onBack={() => setView('choice')}
        />
      ) : (
        <form
          data-test-id="account-create-form"
          className="flex flex-col gap-6"
          onSubmit={(event) => {
            event.preventDefault();
            void handleCreate();
          }}
        >
          <p>
            Your catalog lives on the Minifull server. There is no email or password: the key to it
            is a token, or a passkey added in Settings.
          </p>
          {needsSignupPassword && (
            <TextField
              label="Sign-up password"
              description="This server creates catalogs only with its sign-up password. Ask the server's owner for it."
              type="password"
              value={signupPassword}
              onChange={setSignupPassword}
              autoComplete="off"
              autoFocus
              disabled={isBusy}
              invalid={Boolean(signupPasswordError)}
              errorMessage={signupPasswordError}
              testId="account-signup-password-input"
            />
          )}
          <div className="flex flex-col gap-3">
            <Button
              type="submit"
              variant="heather"
              disabled={isBusy}
              data-test-id="account-create-button"
            >
              {isCreating ? 'Creating…' : 'Create a new catalog'}
            </Button>
            <Button
              type="button"
              variant="outline"
              onClick={() => setView('token')}
              disabled={isBusy}
              data-test-id="account-have-token-button"
            >
              I have a token
            </Button>
            {isPasskeySupported() && (
              <Button
                type="button"
                variant="outline"
                onClick={() => void handlePasskeySignIn()}
                disabled={isBusy}
                data-test-id="account-passkey-button"
              >
                {isSigningIn ? 'Signing in…' : 'Sign in with a passkey'}
              </Button>
            )}
          </div>
          {createError && (
            <p
              role="alert"
              className="text-sm text-destructive"
              data-test-id="account-create-error"
            >
              {createError}
            </p>
          )}
          {signInError && (
            <p
              role="alert"
              className="text-sm text-destructive"
              data-test-id="account-passkey-error"
            >
              {signInError}
            </p>
          )}
        </form>
      )}
    </StartLayout>
  );
};

export default StartScreen;
