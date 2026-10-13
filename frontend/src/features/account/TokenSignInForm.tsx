import type React from 'react';
import { useState } from 'react';
import { storeAccountToken } from '../../api/authState';
import { userMessage } from '../../api/errors';
import { Button } from '../../components/ui/button';
import { isWellFormedToken, readAccount } from './accountApi';
import TokenField from './TokenField';

const MALFORMED_TOKEN_MESSAGE =
  "This isn't a Minifull token. A token is loot_ followed by 32 characters, 0–9 and a–f.";
const UNKNOWN_TOKEN_MESSAGE =
  "The server doesn't know this token. Check that you entered all of it.";
const CHECK_FAILED_MESSAGE = "Couldn't check the token right now. Try again later.";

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
      setError(
        userMessage(checkError, CHECK_FAILED_MESSAGE, { unauthorized: UNKNOWN_TOKEN_MESSAGE }),
      );
      setIsChecking(false);
      return;
    }
    // Stored only now, because the server knows the token.
    storeAccountToken(candidate);
  };

  return (
    <form
      data-test-id="account-token-form"
      className="flex flex-col gap-6"
      onSubmit={(event) => void handleSubmit(event)}
    >
      {/* Password managers fill the token as the password of this username. */}
      <input type="text" name="username" autoComplete="username" hidden />
      <div>
        <h2 className="font-heading text-2xl font-medium">Open your catalog</h2>
        <p className="mt-2 text-muted-foreground">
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
      <div className="flex gap-3">
        <Button
          type="button"
          variant="ghost"
          onClick={onBack}
          disabled={isChecking}
          data-test-id="account-token-back-button"
        >
          Back
        </Button>
        <Button
          type="submit"
          variant="heather"
          className="flex-1"
          disabled={isChecking}
          data-test-id="account-token-submit-button"
        >
          {isChecking ? 'Checking…' : 'Open catalog'}
        </Button>
      </div>
    </form>
  );
};

export default TokenSignInForm;
