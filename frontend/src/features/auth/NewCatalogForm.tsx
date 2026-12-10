import type React from 'react';
import { useState } from 'react';
import { storeSignIn } from './authState';
import { ApiRequestError, userMessage } from '../../api/errors';
import { TextField } from '../../components/fields/TextField';
import { Button } from '../../components/ui/button';
import { createAccount, type SignInResponse } from './accountApi';
import PasskeyOffer from './PasskeyOffer';
import {
  MAX_NAME_LENGTH,
  MAX_PASSWORD_LENGTH,
  nameProblem,
  newPasswordProblem,
  repeatProblem,
} from './passwords';
import { isPasskeySupported } from './webauthn';

const CREATE_FAILED_MESSAGE = "Couldn't create a catalog right now. Try again later.";
const NAME_TAKEN_MESSAGE = 'Another catalog has this name. Choose another one.';
const SIGNUP_CLOSED_MESSAGE =
  'This Loot Explorer server already holds its catalog and creates no more. Sign in to it instead.';
const SIGNUP_PASSWORD_MISSING_MESSAGE = 'Enter the sign-up password.';
const SIGNUP_PASSWORD_WRONG_MESSAGE =
  "This isn't the server's sign-up password. Check it and try again.";

type Problems = { name: string; password: string; again: string; signupPassword: string };

const NO_PROBLEMS: Problems = { name: '', password: '', again: '', signupPassword: '' };

/**
 * *Create a new catalog*: its name and password, typed twice, and the server's sign-up password,
 * whose field appears once the server asks for it. A server without one never asks. Where the
 * browser can make passkeys, the catalog then offers one, and opens with this device signed in.
 */
const NewCatalogForm: React.FC<{ onSignIn: () => void }> = ({ onSignIn }) => {
  const [name, setName] = useState('');
  const [password, setPassword] = useState('');
  const [again, setAgain] = useState('');
  const [needsSignupPassword, setNeedsSignupPassword] = useState(false);
  const [signupPassword, setSignupPassword] = useState('');
  const [problems, setProblems] = useState<Problems>(NO_PROBLEMS);
  const [error, setError] = useState('');
  const [creating, setCreating] = useState(false);
  // The new catalog's sign-in, held while the passkey is offered
  const [created, setCreated] = useState<SignInResponse | null>(null);

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    // The name is trimmed, as the server wants it; a password is sent as it was typed.
    const trimmedName = name.trim();
    const sentSignupPassword = signupPassword.trim();
    const found: Problems = {
      name: nameProblem(trimmedName),
      password: newPasswordProblem(password),
      again: repeatProblem(password, again),
      signupPassword:
        needsSignupPassword && sentSignupPassword === '' ? SIGNUP_PASSWORD_MISSING_MESSAGE : '',
    };
    setProblems(found);
    setError('');
    if (Object.values(found).some((problem) => problem !== '')) return;

    setCreating(true);
    let signIn: SignInResponse;
    try {
      signIn = await createAccount({
        name: trimmedName,
        password,
        signupPassword: needsSignupPassword ? sentSignupPassword : undefined,
      });
    } catch (failure) {
      setCreating(false);
      if (failure instanceof ApiRequestError && failure.code === 'invalid_signup_password') {
        // The first refusal only asks for the password, because none was sent.
        if (needsSignupPassword) {
          setProblems({ ...NO_PROBLEMS, signupPassword: SIGNUP_PASSWORD_WRONG_MESSAGE });
        }
        setNeedsSignupPassword(true);
      } else if (failure instanceof ApiRequestError && failure.code === 'name_taken') {
        setProblems({ ...NO_PROBLEMS, name: NAME_TAKEN_MESSAGE });
      } else {
        setError(
          userMessage(failure, CREATE_FAILED_MESSAGE, { signup_closed: SIGNUP_CLOSED_MESSAGE }),
        );
      }
      return;
    }
    // The catalog opens once the sign-in is stored.
    if (isPasskeySupported()) setCreated(signIn);
    else storeSignIn(signIn);
  };

  if (created !== null) {
    return <PasskeyOffer password={password} onDone={() => storeSignIn(created)} />;
  }

  return (
    <form
      data-test-id="account-new-catalog-form"
      className="flex flex-col gap-6"
      onSubmit={(event) => void handleSubmit(event)}
    >
      <div>
        <h2 className="font-heading text-2xl font-medium">Create a new catalog</h2>
        <p className="mt-2 text-muted-foreground">
          The name and the password sign you in on every device. No email: nothing is sent to you.
          If you forget the password, a passkey of the catalog sets a new one, or whoever runs this
          server does.
        </p>
      </div>
      <TextField
        label="Name"
        value={name}
        onChange={setName}
        autoComplete="username"
        maxLength={MAX_NAME_LENGTH}
        disabled={creating}
        invalid={Boolean(problems.name)}
        errorMessage={problems.name}
        testId="account-new-name-input"
      />
      <TextField
        label="Password"
        description="12 characters or more. A phrase of a few words is easy to remember."
        type="password"
        value={password}
        onChange={setPassword}
        autoComplete="new-password"
        maxLength={MAX_PASSWORD_LENGTH}
        disabled={creating}
        invalid={Boolean(problems.password)}
        errorMessage={problems.password}
        testId="account-new-password-input"
      />
      <TextField
        label="Password again"
        type="password"
        value={again}
        onChange={setAgain}
        autoComplete="new-password"
        maxLength={MAX_PASSWORD_LENGTH}
        disabled={creating}
        invalid={Boolean(problems.again)}
        errorMessage={problems.again}
        testId="account-new-password-again-input"
      />
      {needsSignupPassword && (
        <TextField
          label="Sign-up password"
          description="This server creates catalogs only with its sign-up password. Ask the server's owner for it."
          type="password"
          value={signupPassword}
          onChange={setSignupPassword}
          autoComplete="off"
          autoFocus
          disabled={creating}
          invalid={Boolean(problems.signupPassword)}
          errorMessage={problems.signupPassword}
          testId="account-signup-password-input"
        />
      )}
      <div className="flex flex-col gap-3">
        <Button
          type="submit"
          variant="heather"
          disabled={creating}
          data-test-id="account-new-catalog-button"
        >
          {creating ? 'Creating…' : 'Create catalog'}
        </Button>
        <Button
          type="button"
          variant="ghost"
          onClick={onSignIn}
          disabled={creating}
          data-test-id="account-new-catalog-back-button"
        >
          Back to sign in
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
  );
};

export default NewCatalogForm;
