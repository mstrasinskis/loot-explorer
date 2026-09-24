import type React from 'react';
import { signOut } from '../../api/authState';
import { SERVER_UNREACHABLE_MESSAGE, ServerUnreachableError } from '../../api/client';
import { Button } from '../../components/ui/button';
import { useAppDialog } from '../../hooks/useAppDialog';
import { useUserStore } from '../../store';
import { TokenField, useAccount } from '../account';

const LOAD_FAILED_MESSAGE = "Couldn't load the account details. Try again later.";

const SettingsAccountSection: React.FC = () => {
  // Never null here, because the start screen shows while no token is stored.
  const accountToken = useUserStore((state) => state.accountToken) ?? '';
  const { data: account, error } = useAccount();
  const { dialogNode, showConfirm } = useAppDialog();

  const handleSignOut = async () => {
    const confirmed = await showConfirm({
      title: 'Sign out?',
      message:
        "This catalog can't be opened again without its token. Copy the token to a safe place first.",
      variant: 'danger',
      confirmLabel: 'Sign out',
    });
    if (confirmed) signOut();
  };

  return (
    <div data-test-id="settings-account-section" className="space-y-4">
      <TokenField
        label="Token"
        value={accountToken}
        autoComplete="off"
        description="The only key to this catalog. A lost token can't be recovered."
        testIdPrefix="settings-account-token"
      />

      {account ? (
        <p className="theme-muted-text text-sm">
          Created{' '}
          <span data-test-id="settings-account-created">
            {new Date(account.createdAt).toLocaleDateString()}
          </span>
          {' · '}
          <span data-test-id="settings-account-item-count">
            {account.itemCount} {account.itemCount === 1 ? 'item' : 'items'}
          </span>
        </p>
      ) : error ? (
        <div
          data-test-id="settings-account-error"
          className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-600 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300"
        >
          {error instanceof ServerUnreachableError
            ? SERVER_UNREACHABLE_MESSAGE
            : LOAD_FAILED_MESSAGE}
        </div>
      ) : (
        <p className="text-sm text-slate-500 dark:text-slate-400">Loading...</p>
      )}

      <Button
        type="button"
        variant="destructive"
        onClick={() => void handleSignOut()}
        data-test-id="settings-sign-out-button"
      >
        Sign out
      </Button>
      {dialogNode}
    </div>
  );
};

export default SettingsAccountSection;
