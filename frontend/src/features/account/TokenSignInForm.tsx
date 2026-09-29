import type React from 'react';
import { useState } from 'react';
import { storeAccountToken } from '../../api/authState';
import {
  ApiRequestError,
  SERVER_UNREACHABLE_MESSAGE,
  ServerUnreachableError,
} from '../../api/client';
import { Button } from '../../components/ui/button';
import { isWellFormedToken, readAccount } from './accountApi';
import TokenField from './TokenField';

const MALFORMED_TOKEN_MESSAGE =
  "This isn't a Loot Explorer token. A token is saccus_ followed by 32 characters, 0–9 and a–f.";
const UNKNOWN_TOKEN_MESSAGE =
  "The server doesn't know this token. Check that you entered all of it.";
const CHECK_FAILED_MESSAGE = "Couldn't check the token right now. Try again later.";

const checkErrorMessage = (error: unknown): string => {
  if (error instanceof ApiRequestError && error.code === 'unauthorized') {
    return UNKNOWN_TOKEN_MESSAGE;
  }
  return error instanceof ServerUnreachableError
    ? SERVER_UNREACHABLE_MESSAGE
    : CHECK_FAILED_MESSAGE;
};

type TokenSignInFormProps = {
  initialToken: string;
  onBack: () => void;
};

const TokenSignInForm: React.FC<TokenSignInFormProps> = ({ initialToken, onBack }) => {
  const [token, setToken] = useState(initialToken);
  const [error, setError] = useState('');
  const [isChecking, setIsChecking] = useState(false);

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const candidate = token.trim();
    if (!isWellFormedToken(candidate)) {
      setError(MALFORMED_TOKEN_MESSAGE);
      return;
    }

    setError('');
    setIsChecking(true);
    try {
      await readAccount(candidate);
    } catch (checkError) {
      console.error('Token check failed:', checkError);
      setError(checkErrorMessage(checkError));
      setIsChecking(false);
      return;
    }
    // Stored only now, because the server knows the token.
    storeAccountToken(candidate);
  };

  return (
    <form
      data-test-id="account-token-form"
      className="space-y-6"
      onSubmit={(event) => void handleSubmit(event)}
    >
      {/* Password managers fill the token as the password of this username. */}
      <input type="text" name="username" autoComplete="username" hidden />
      <div className="space-y-2">
        <h2 className="theme-heading text-lg font-bold">Open your catalog</h2>
        <p className="theme-muted-text text-sm">
          Enter the token that you saved when you created it.
        </p>
      </div>
      <TokenField
        label="Token"
        value={token}
        onChange={setToken}
        autoComplete="current-password"
        name="password"
        errorMessage={error || undefined}
        disabled={isChecking}
        testIdPrefix="account-token"
      />
      <div className="flex gap-2">
        <Button
          type="button"
          variant="outline"
          onClick={onBack}
          disabled={isChecking}
          data-test-id="account-token-back-button"
        >
          Back
        </Button>
        <Button
          type="submit"
          className="flex-1"
          disabled={isChecking}
          data-test-id="account-token-submit-button"
        >
          {isChecking ? 'Checking...' : 'Open catalog'}
        </Button>
      </div>
    </form>
  );
};

export default TokenSignInForm;
