import type React from 'react';
import { useState } from 'react';
import { CheckboxField } from '../../components/fields/CheckboxField';
import { Button } from '../../components/ui/button';
import TokenField from './TokenField';

type SettingsNewTokenFormProps = {
  token: string;
  // Whether it took the place of a token, which then stopped working, rather than being the
  // catalog's backup token.
  replaced: boolean;
  // When the catalog was created, which names it for the password manager.
  createdAt: number;
  onDone: () => void;
};

/** The token that *New token* or *Make a backup token* made, until the person says they saved it. */
const SettingsNewTokenForm: React.FC<SettingsNewTokenFormProps> = ({
  token,
  replaced,
  createdAt,
  onDone,
}) => {
  const [isSaved, setIsSaved] = useState(false);
  // The username that the start screen gave the catalog's first token, so that a password manager
  // offers to update the token it saved then.
  const username = `Minifull catalog ${new Date(createdAt).toLocaleString()}`;

  return (
    <form
      data-test-id="settings-new-token-form"
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        onDone();
      }}
    >
      {/* Password managers save the token as the password of this username. */}
      <input type="text" name="username" autoComplete="username" value={username} readOnly hidden />
      <TokenField
        label="New token"
        value={token}
        autoComplete="new-password"
        name="password"
        description={
          replaced
            ? "The old token no longer works. Save this one in a password manager or another safe place: a lost token can't be recovered."
            : "Save this token in a password manager or another safe place: a lost token can't be recovered."
        }
        testIdPrefix="settings-new-token"
      />
      <CheckboxField
        label="I saved my token"
        value={isSaved}
        onChange={setIsSaved}
        testId="settings-new-token-saved-checkbox"
      />
      <Button
        type="submit"
        size="sm"
        className="self-start"
        disabled={!isSaved}
        data-test-id="settings-new-token-done-button"
      >
        Done
      </Button>
    </form>
  );
};

export default SettingsNewTokenForm;
