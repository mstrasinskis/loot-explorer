import type React from 'react';
import { useState } from 'react';
import { TextField } from '../../components/fields/TextField';
import { Button } from '../../components/ui/button';
import { changePassword } from './accountApi';
import {
  MAX_PASSWORD_LENGTH,
  confirmedChangeMessage,
  newPasswordProblem,
  repeatProblem,
} from './passwords';

const CHANGE_FAILED_MESSAGE = 'The password could not be changed. Please try again.';

type ChangePasswordFormProps = {
  onDone: () => void;
  onCancel: () => void;
};

/** *Change password*: the current password, then the new one, typed twice. */
const ChangePasswordForm: React.FC<ChangePasswordFormProps> = ({ onDone, onCancel }) => {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [again, setAgain] = useState('');
  const [problems, setProblems] = useState({ next: '', again: '' });
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const handleSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (current === '') return;
    const found = { next: newPasswordProblem(next), again: repeatProblem(next, again) };
    setProblems(found);
    setError('');
    if (found.next || found.again) return;
    setSaving(true);
    try {
      await changePassword(current, next);
    } catch (failure) {
      setError(confirmedChangeMessage(failure, CHANGE_FAILED_MESSAGE));
      setSaving(false);
      return;
    }
    onDone();
  };

  return (
    <form
      data-test-id="settings-change-password-form"
      className="flex flex-col gap-4"
      onSubmit={(event) => void handleSubmit(event)}
    >
      <TextField
        label="Current password"
        type="password"
        value={current}
        onChange={setCurrent}
        autoComplete="current-password"
        maxLength={MAX_PASSWORD_LENGTH}
        autoFocus
        disabled={saving}
        invalid={Boolean(error)}
        errorMessage={error}
        testId="settings-current-password-input"
      />
      <TextField
        label="New password"
        description="12 characters or more. Your other devices sign in again with it."
        type="password"
        value={next}
        onChange={setNext}
        autoComplete="new-password"
        maxLength={MAX_PASSWORD_LENGTH}
        disabled={saving}
        invalid={Boolean(problems.next)}
        errorMessage={problems.next}
        testId="settings-new-password-input"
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
        testId="settings-new-password-again-input"
      />
      <div className="flex gap-3">
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={onCancel}
          disabled={saving}
          data-test-id="settings-change-password-cancel-button"
        >
          Cancel
        </Button>
        <Button
          type="submit"
          variant="heather"
          size="sm"
          disabled={saving || current === ''}
          data-test-id="settings-change-password-save-button"
        >
          {saving ? 'Saving…' : 'Save password'}
        </Button>
      </div>
    </form>
  );
};

export default ChangePasswordForm;
