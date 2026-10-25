import { useState } from 'react';
import { storeNewAccount } from './authState';
import { ApiRequestError, userMessage } from '../../api/errors';
import { TextField } from '../../components/fields/TextField';
import { createAccount } from './accountApi';

export const CREATE_FAILED_MESSAGE = "Couldn't create a catalog right now. Try again later.";
const SIGNUP_PASSWORD_MISSING_MESSAGE = 'Enter the sign-up password.';
const SIGNUP_PASSWORD_WRONG_MESSAGE =
  "This isn't the server's sign-up password. Check it and try again.";

type CreationMethod = 'token' | 'passkey';

/**
 * The creation of a catalog, with a token or with a passkey: the method that runs, the text of
 * its failure, and the server's sign-up password, whose field appears once the server asks for it.
 * A server without one never asks.
 */
export const useCatalogCreation = () => {
  const [creating, setCreating] = useState<CreationMethod | null>(null);
  const [error, setError] = useState('');
  const [needsSignupPassword, setNeedsSignupPassword] = useState(false);
  const [signupPassword, setSignupPassword] = useState('');
  const [signupPasswordError, setSignupPasswordError] = useState('');

  /**
   * Run a creation, with the sign-up password, trimmed, once the server has asked for it. `run`
   * returns the text of a failure that threw nothing, and `failureMessage` words what it throws,
   * or gives null to say nothing.
   */
  const create = async (
    method: CreationMethod,
    run: (signupPassword: string | undefined) => Promise<string | undefined>,
    failureMessage: (failure: unknown) => string | null,
  ): Promise<void> => {
    const password = signupPassword.trim();
    if (needsSignupPassword && password === '') {
      setSignupPasswordError(SIGNUP_PASSWORD_MISSING_MESSAGE);
      return;
    }

    setError('');
    setSignupPasswordError('');
    setCreating(method);
    try {
      setError((await run(needsSignupPassword ? password : undefined)) ?? '');
    } catch (failure) {
      if (failure instanceof ApiRequestError && failure.code === 'invalid_signup_password') {
        // The first refusal only asks for the password, because none was sent.
        if (needsSignupPassword) setSignupPasswordError(SIGNUP_PASSWORD_WRONG_MESSAGE);
        setNeedsSignupPassword(true);
      } else {
        setError(failureMessage(failure) ?? '');
      }
    }
    setCreating(null);
  };

  /** Create a catalog with a token, which the start screen then shows until the person saved it. */
  const createWithToken = () =>
    create(
      'token',
      async (password) => {
        storeNewAccount(await createAccount(password));
        return undefined;
      },
      (failure) => userMessage(failure, CREATE_FAILED_MESSAGE),
    );

  const signupPasswordField = needsSignupPassword && (
    <TextField
      label="Sign-up password"
      description="This server creates catalogs only with its sign-up password. Ask the server's owner for it."
      type="password"
      value={signupPassword}
      onChange={setSignupPassword}
      autoComplete="off"
      autoFocus
      disabled={creating !== null}
      invalid={Boolean(signupPasswordError)}
      errorMessage={signupPasswordError}
      testId="account-signup-password-input"
    />
  );

  return { creating, error, signupPasswordField, create, createWithToken };
};
