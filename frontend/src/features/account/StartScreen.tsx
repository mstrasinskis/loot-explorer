import type React from 'react';
import { useState } from 'react';
import { storeNewAccount } from '../../api/authState';
import { SERVER_UNREACHABLE_MESSAGE, ServerUnreachableError } from '../../api/client';
import { Alert, AlertDescription, AlertTitle } from '../../components/ui/alert';
import { Button } from '../../components/ui/button';
import { type CreateAccountResponse, createAccount } from './accountApi';
import StartLayout from './StartLayout';
import TokenSignInForm from './TokenSignInForm';

const CREATE_FAILED_MESSAGE = "Couldn't create a catalog right now. Try again later.";

type StartScreenProps = {
  // The stored token that the server rejected, or null when no token is stored.
  rejectedToken: string | null;
};

const StartScreen: React.FC<StartScreenProps> = ({ rejectedToken }) => {
  const [view, setView] = useState<'choice' | 'token'>(rejectedToken === null ? 'choice' : 'token');
  const [isCreating, setIsCreating] = useState(false);
  const [createError, setCreateError] = useState('');

  const handleCreate = async () => {
    setCreateError('');
    setIsCreating(true);
    let account: CreateAccountResponse;
    try {
      account = await createAccount();
    } catch (error) {
      console.error('Account creation failed:', error);
      setCreateError(
        error instanceof ServerUnreachableError
          ? SERVER_UNREACHABLE_MESSAGE
          : CREATE_FAILED_MESSAGE,
      );
      setIsCreating(false);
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
            The Saccus server doesn't know the saved token. Check it below, or create a new catalog.
          </AlertDescription>
        </Alert>
      )}

      {view === 'token' ? (
        <TokenSignInForm initialToken={rejectedToken ?? ''} onBack={() => setView('choice')} />
      ) : (
        <div className="space-y-6">
          <p className="theme-muted-text text-center text-sm">
            Your catalog lives on the Saccus server. There is no email or password: a token is the
            only key to it.
          </p>
          <div className="space-y-3">
            <Button
              type="button"
              size="lg"
              className="w-full"
              onClick={() => void handleCreate()}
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
        </div>
      )}
    </StartLayout>
  );
};

export default StartScreen;
