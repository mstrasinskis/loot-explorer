import type React from 'react';
import { useState } from 'react';
import { storeSignIn } from './authState';
import { ApiRequestError, userMessage } from '../../api/errors';
import { TextField } from '../../components/fields/TextField';
import { Button } from '../../components/ui/button';
import { createAccount, readAccountOptions, type SignInResponse } from './accountApi';
import { deviceLabel } from './deviceLabel';
import { MAX_NAME_LENGTH, nameProblem } from './names';
import { createPasskey, forgetPasskey, isCeremonyCancelled, isCeremonyRefusal } from './webauthn';

const CREATE_FAILED_MESSAGE = "Couldn't create a catalog right now. Try again later.";
const NAME_TAKEN_MESSAGE = 'Another catalog has this name. Choose another one.';
const SIGNUP_CLOSED_MESSAGE =
  'This Loot Explorer server already holds its catalog and creates no more. Sign in to it instead.';
const SIGNUP_PASSWORD_MISSING_MESSAGE = 'Enter the sign-up password.';
const SIGNUP_PASSWORD_WRONG_MESSAGE =
  "This isn't the server's sign-up password. Check it and try again.";
const PASSKEY_EXPIRED_MESSAGE = 'The passkey prompt timed out. Try again.';
const UNSUPPORTED_MESSAGE = "This browser can't make the passkey that a catalog needs.";

type Problems = { name: string; signupPassword: string };

const NO_PROBLEMS: Problems = { name: '', signupPassword: '' };

/**
 * *Create a new catalog*: its name, and the server's sign-up password, whose field appears once
 * the server asks for it. A server without one never asks. The catalog's first passkey, which
 * this device makes, signs in, and the catalog opens (ADR-0043).
 */
const NewCatalogForm: React.FC<{ onSignIn: () => void }> = ({ onSignIn }) => {
  const [name, setName] = useState('');
  const [needsSignupPassword, setNeedsSignupPassword] = useState(false);
  const [signupPassword, setSignupPassword] = useState('');
  const [problems, setProblems] = useState<Problems>(NO_PROBLEMS);
  const [error, setError] = useState('');
  const [creating, setCreating] = useState(false);

  const refuse = (failure: unknown) => {
    if (failure instanceof ApiRequestError && failure.code === 'invalid_signup_password') {
      // The first refusal only asks for the password, because none was sent.
      if (needsSignupPassword) {
        setProblems({ ...NO_PROBLEMS, signupPassword: SIGNUP_PASSWORD_WRONG_MESSAGE });
      }
      setNeedsSignupPassword(true);
    } else if (failure instanceof ApiRequestError && failure.code === 'name_taken') {
      setProblems({ ...NO_PROBLEMS, name: NAME_TAKEN_MESSAGE });
    } else if (isCeremonyRefusal(failure, 'NotSupportedError')) {
      setError(UNSUPPORTED_MESSAGE);
    } else if (!isCeremonyCancelled(failure)) {
      // A dismissed prompt leaves the form as it was.
      setError(
        userMessage(failure, CREATE_FAILED_MESSAGE, {
          signup_closed: SIGNUP_CLOSED_MESSAGE,
          invalid_request: PASSKEY_EXPIRED_MESSAGE,
        }),
      );
    }
  };

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    // The name is trimmed, as the server wants it.
    const trimmedName = name.trim();
    const sentSignupPassword = signupPassword.trim();
    const found: Problems = {
      name: nameProblem(trimmedName),
      signupPassword:
        needsSignupPassword && sentSignupPassword === '' ? SIGNUP_PASSWORD_MISSING_MESSAGE : '',
    };
    setProblems(found);
    setError('');
    if (Object.values(found).some((problem) => problem !== '')) return;

    setCreating(true);
    let signIn: SignInResponse;
    let registration: Record<string, unknown> | null = null;
    let rpId = '';
    try {
      const options = await readAccountOptions({
        name: trimmedName,
        signupPassword: needsSignupPassword ? sentSignupPassword : undefined,
      });
      rpId = (options.creation.rp as { id: string }).id;
      registration = await createPasskey(options.creation);
      signIn = await createAccount({ label: deviceLabel(), registration });
    } catch (failure) {
      setCreating(false);
      // The server refused the passkey that the device made, as for a name taken meanwhile, so
      // no catalog holds it. A 5xx might have come after the commit.
      if (registration !== null && failure instanceof ApiRequestError && failure.status < 500) {
        void forgetPasskey(rpId, String(registration.id));
      }
      refuse(failure);
      return;
    }
    // The catalog opens once the sign-in is stored.
    storeSignIn(signIn);
  };

  return (
    <form
      data-test-id="account-new-catalog-form"
      className="flex flex-col gap-6"
      onSubmit={(event) => void handleSubmit(event)}
    >
      <div>
        <h2 className="font-heading text-2xl font-medium">Create a new catalog</h2>
        <p className="mt-2 text-muted-foreground">
          Give it a name, then make its passkey with this device's unlock. The passkey signs you in,
          and your password manager can sync it to your other devices. No password and no email:
          nothing is sent to you.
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
      {needsSignupPassword && (
        <TextField
          label="Sign-up password"
          description="This server creates catalogs only with its sign-up password. Ask the server's owner for it."
          type="password"
          value={signupPassword}
          onChange={setSignupPassword}
          // The server's own password, which the person was given: with "off", Safari offers to make
          // up a new one.
          autoComplete="current-password"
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
