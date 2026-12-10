import type React from 'react';
import { useState } from 'react';
import { storeSignIn } from './authState';
import { userMessage } from '../../api/errors';
import { TextField } from '../../components/fields/TextField';
import { Button } from '../../components/ui/button';
import type { SignInResponse } from './accountApi';
import { readResetOptions, resetPassword } from './passkeysApi';
import { MAX_PASSWORD_LENGTH, newPasswordProblem, repeatProblem } from './passwords';
import { getAssertion, isCeremonyCancelled, isPasskeySupported } from './webauthn';

const RESET_FAILED_MESSAGE = "Couldn't set a new password right now. Try again later.";
const PASSKEY_UNKNOWN_MESSAGE =
  "The server doesn't know this passkey. Without a passkey of your catalog, whoever runs this server can set a new password.";
const PASSKEY_EXPIRED_MESSAGE = 'The passkey prompt timed out. Try again.';

/**
 * *Forgot your password?*: a new password, typed twice, which a passkey of the catalog confirms.
 * The passkey names the catalog, so no name is asked for. Every other device signs out, and the
 * catalog opens with this one signed in (ADR-0042).
 */
const ResetPasswordForm: React.FC<{ onSignIn: () => void }> = ({ onSignIn }) => {
  const [password, setPassword] = useState('');
  const [again, setAgain] = useState('');
  const [problems, setProblems] = useState({ password: '', again: '' });
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const passkeySupported = isPasskeySupported();

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const found = { password: newPasswordProblem(password), again: repeatProblem(password, again) };
    setProblems(found);
    setError('');
    if (found.password || found.again) return;
    setSaving(true);
    let signIn: SignInResponse;
    try {
      const options = await readResetOptions();
      const assertion = await getAssertion(options.request);
      signIn = await resetPassword({ assertion, newPassword: password });
    } catch (failure) {
      setSaving(false);
      // A dismissed prompt leaves the form as it was.
      if (!isCeremonyCancelled(failure)) {
        setError(
          userMessage(failure, RESET_FAILED_MESSAGE, {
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
    <form
      data-test-id="account-reset-form"
      className="flex flex-col gap-6"
      onSubmit={(event) => void handleSubmit(event)}
    >
      <div>
        <h2 className="font-heading text-2xl font-medium">Set a new password</h2>
        <p className="mt-2 text-muted-foreground">
          {passkeySupported
            ? "A passkey of your catalog confirms that it's you. Every other device signs out. Without a passkey, whoever runs this server can set a new password."
            : "This browser can't use a passkey here. Whoever runs this server can set a new password, or try a browser that can."}
        </p>
      </div>
      {passkeySupported && (
        <>
          <TextField
            label="New password"
            description="12 characters or more. A phrase of a few words is easy to remember."
            type="password"
            value={password}
            onChange={setPassword}
            autoComplete="new-password"
            maxLength={MAX_PASSWORD_LENGTH}
            autoFocus
            disabled={saving}
            invalid={Boolean(problems.password)}
            errorMessage={problems.password}
            testId="account-reset-password-input"
          />
          <TextField
            label="New password again"
            type="password"
            value={again}
            onChange={setAgain}
            autoComplete="new-password"
            maxLength={MAX_PASSWORD_LENGTH}
            disabled={saving}
            invalid={Boolean(problems.again)}
            errorMessage={problems.again}
            testId="account-reset-password-again-input"
          />
        </>
      )}
      <div className="flex flex-col gap-3">
        {passkeySupported && (
          <Button
            type="submit"
            variant="heather"
            disabled={saving}
            data-test-id="account-reset-button"
          >
            {saving ? 'Saving…' : 'Confirm with a passkey'}
          </Button>
        )}
        <Button
          type="button"
          variant="ghost"
          onClick={onSignIn}
          disabled={saving}
          data-test-id="account-reset-back-button"
        >
          Back to sign in
        </Button>
      </div>
      {error && (
        <p role="alert" className="text-sm text-destructive" data-test-id="account-reset-error">
          {error}
        </p>
      )}
    </form>
  );
};

export default ResetPasswordForm;
