import type React from 'react';
import { useState } from 'react';
import { CheckboxField } from '../../components/fields/CheckboxField';
import { Button } from '../../components/ui/button';
import type { CreateAccountResponse } from './accountApi';
import StartLayout from './StartLayout';
import TokenField from './TokenField';

type NewTokenFormProps = {
  account: CreateAccountResponse;
  onContinue: () => void;
};

const NewTokenForm: React.FC<NewTokenFormProps> = ({ account, onContinue }) => {
  const [isSaved, setIsSaved] = useState(false);
  // The creation time tells catalogs apart, so a password manager never offers to overwrite
  // an older catalog's token with this one.
  const username = `Loot Explorer catalog ${new Date(account.createdAt).toLocaleString()}`;

  return (
    <StartLayout>
      <form
        data-test-id="account-new-token-form"
        className="space-y-6"
        onSubmit={(event) => {
          event.preventDefault();
          onContinue();
        }}
      >
        {/* Password managers save the token as the password of this username. */}
        <input
          type="text"
          name="username"
          autoComplete="username"
          value={username}
          readOnly
          hidden
        />
        <div className="space-y-2">
          <h2 className="theme-heading text-lg font-bold">Your new catalog</h2>
          <p className="theme-muted-text text-sm">
            This token is the only key to your catalog. Save it in a password manager or another
            safe place. A lost token can't be recovered.
          </p>
        </div>
        <TokenField
          label="Token"
          value={account.token}
          autoComplete="new-password"
          name="password"
          testIdPrefix="account-new-token"
        />
        <CheckboxField
          label="I saved my token"
          value={isSaved}
          onChange={setIsSaved}
          testId="account-new-token-saved-checkbox"
        />
        <Button
          type="submit"
          className="w-full"
          disabled={!isSaved}
          data-test-id="account-new-token-continue-button"
        >
          Continue
        </Button>
      </form>
    </StartLayout>
  );
};

export default NewTokenForm;
