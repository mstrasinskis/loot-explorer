import type React from 'react';
import { useState } from 'react';
import { storeNewAccount } from '../../api/authState';
import {
  ApiRequestError,
  SERVER_UNREACHABLE_MESSAGE,
  ServerUnreachableError,
} from '../../api/client';
import { TextField } from '../../components/fields';
import { Alert, AlertDescription, AlertTitle } from '../../components/ui/alert';
import { Button } from '../../components/ui/button';
import { type CreateAccountResponse, createAccount } from './accountApi';
import StartLayout from './StartLayout';
import TokenSignInForm from './TokenSignInForm';

const CREATE_FAILED_MESSAGE = "Couldn't create a catalog right now. Try again later.";
const SIGNUP_PASSWORD_MISSING_MESSAGE = 'Enter the sign-up password.';
const SIGNUP_PASSWORD_WRONG_MESSAGE =
  "This isn't the server's sign-up password. Check it and try again.";

type StartScreenProps = {
  // The stored token that the server rejected, or null when no token is stored.
  rejectedToken: string | null;
};

const StartScreen: React.FC<StartScreenProps> = ({ rejectedToken }) => {
  const [view, setView] = useState<'choice' | 'token'>(rejectedToken === null ? 'choice' : 'token');
  const [isCreating, setIsCreating] = useState(false);
  const [createError, setCreateError] = useState('');
  // The field appears once the server asks for its sign-up password. A server without one never
  // asks.
  const [needsSignupPassword, setNeedsSignupPassword] = useState(false);
  const [signupPassword, setSignupPassword] = useState('');
  const [signupPasswordError, setSignupPasswordError] = useState('');

  const handleCreate = async () => {
    const password = signupPassword.trim();
    if (needsSignupPassword && password === '') {
      setSignupPasswordError(SIGNUP_PASSWORD_MISSING_MESSAGE);
      return;
    }

    setCreateError('');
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
      console.error('Account creation failed:', error);
      setCreateError(
        error instanceof ServerUnreachableError
          ? SERVER_UNREACHABLE_MESSAGE
          : CREATE_FAILED_MESSAGE,
      );
      return;
    }
    storeNewAccount(account);
  };

  return (
    <StartLayout>
      {rejectedToken !== null && (
        <Alert data-test-id="account-rejected-notice">
          <AlertTitle>Your token was not accepted</AlertTitle>
          <AlertDescription>
            The Loot Explorer server doesn't know the saved token. Check it below, or create a new
            catalog.
          </AlertDescription>
        </Alert>
      )}

      {view === 'token' ? (
        <TokenSignInForm initialToken={rejectedToken ?? ''} onBack={() => setView('choice')} />
      ) : (
        <form
          data-test-id="account-create-form"
          className="space-y-6"
          onSubmit={(event) => {
            event.preventDefault();
            void handleCreate();
          }}
        >
          <p className="theme-muted-text text-center text-sm">
            Your catalog lives on the Loot Explorer server. There is no email or password: a token
            is the only key to it.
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
              disabled={isCreating}
              invalid={Boolean(signupPasswordError)}
              errorMessage={signupPasswordError}
              testId="account-signup-password-input"
            />
          )}
          <div className="space-y-3">
            <Button
              type="submit"
              size="lg"
              className="w-full"
              disabled={isCreating}
              data-test-id="account-create-button"
            >
              {isCreating ? 'Creating...' : 'Create a new catalog'}
            </Button>
            <Button
              type="button"
              size="lg"
              variant="outline"
              className="w-full"
              onClick={() => setView('token')}
              disabled={isCreating}
              data-test-id="account-have-token-button"
            >
              I have a token
            </Button>
          </div>
          {createError && (
            <p
              role="alert"
              className="text-center text-sm font-semibold text-red-600 dark:text-red-300"
              data-test-id="account-create-error"
            >
              {createError}
            </p>
          )}
        </form>
      )}
    </StartLayout>
  );
};

export default StartScreen;
