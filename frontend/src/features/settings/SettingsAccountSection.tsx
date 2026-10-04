import { useMutation } from '@tanstack/react-query';
import type React from 'react';
import { useNavigate } from 'react-router-dom';
import { signOut } from '../../api/authState';
import LoadError from '../../components/app/LoadError';
import { Button } from '../../components/ui/button';
import { useAppDialog } from '../../hooks/useAppDialog';
import { routes } from '../../routes';
import { useUserStore } from '../../store';
import { deleteAccount, useAccount } from '../account/accountApi';
import TokenField from '../account/TokenField';

const SettingsAccountSection: React.FC = () => {
  // Never null here, because the start screen shows while no token is stored.
  const accountToken = useUserStore((state) => state.accountToken) ?? '';
  const { data: account, error, isError, isFetching, refetch } = useAccount();
  const { dialogNode, showAlert, showConfirm } = useAppDialog();
  const { mutateAsync: deleteCatalog, isPending: isDeleting } = useMutation({
    mutationFn: deleteAccount,
  });
  const navigate = useNavigate();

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

  const handleDelete = async () => {
    const count = account?.itemCount ?? 0;
    const confirmed = await showConfirm({
      title: 'Delete this catalog?',
      message: `This permanently deletes the catalog with its ${count} ${count === 1 ? 'item' : 'items'}, their photos and the AI statistics. The token stops working at once.`,
      variant: 'danger',
      confirmLabel: 'Delete catalog',
    });
    if (!confirmed) return;
    try {
      await deleteCatalog();
    } catch (error) {
      console.error('Delete error:', error);
      void showAlert({
        title: 'Delete failed',
        message: 'The catalog could not be deleted. Please try again.',
        variant: 'danger',
      });
      return;
    }
    // The start screen shows once the token is gone. The URL goes to the home page, so that
    // the next catalog opens there rather than in the deleted one's Settings.
    signOut();
    navigate(routes.home);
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
      ) : isError && !isFetching ? (
        <LoadError
          error={error}
          message="Couldn't load the account details."
          onRetry={() => void refetch()}
          testId="settings-account-error"
        />
      ) : (
        <p className="text-sm text-slate-500 dark:text-slate-400">Loading...</p>
      )}

      <div className="flex flex-wrap gap-3">
        <Button
          type="button"
          variant="destructive"
          onClick={() => void handleSignOut()}
          data-test-id="settings-sign-out-button"
        >
          Sign out
        </Button>
        <Button
          type="button"
          variant="destructive"
          disabled={!account || isDeleting}
          onClick={() => void handleDelete()}
          data-test-id="settings-delete-account-button"
        >
          Delete catalog
        </Button>
      </div>
      {dialogNode}
    </div>
  );
};

export default SettingsAccountSection;
