import { useMutation } from '@tanstack/react-query';
import type React from 'react';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { closeCatalog, storeAccountToken } from '../../api/authState';
import { userMessage } from '../../api/errors';
import LoadError from '../../components/app/LoadError';
import { Button } from '../../components/ui/button';
import { useAppDialog } from '../../hooks/useAppDialog';
import { routes } from '../../routes';
import { useUserStore } from '../../store';
import { things } from '../../utils/formatUtils';
import { deleteAccount, replaceToken, signOut, useAccount } from '../account/accountApi';
import TokenField from '../account/TokenField';
import SettingsNewTokenForm from './SettingsNewTokenForm';

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

const SettingsAccountSection: React.FC = () => {
  // Never null here, because the start screen shows while no token is stored.
  const accountToken = useUserStore((state) => state.accountToken) ?? '';
  const signedInWithPasskey = useUserStore((state) => state.signedInWithPasskey);
  const { data: account, error, isError, isFetching, refetch } = useAccount();
  // The server's word once the account is in, and this device's until then, so that a sign-in's
  // secret never shows as the token.
  const byPasskey = account ? account.signedInBy === 'passkey' : signedInWithPasskey;
  // The token that *New token* made, shown until the person says they saved it.
  const [newToken, setNewToken] = useState<string | null>(null);
  const { dialogNode, showAlert, showConfirm } = useAppDialog();
  const { mutateAsync: deleteCatalog, isPending: isDeleting } = useMutation({
    mutationFn: deleteAccount,
  });
  const { mutateAsync: makeNewToken, isPending: isReplacing } = useMutation({
    mutationFn: replaceToken,
  });
  const navigate = useNavigate();

  const handleSignOut = async () => {
    const confirmed = await showConfirm({
      title: 'Sign out?',
      message: signedInWithPasskey
        ? 'You can open the catalog again with a passkey or the token.'
        : "This catalog can't be opened again without its token. Copy the token to a safe place first.",
      variant: 'danger',
      confirmLabel: 'Sign out',
    });
    if (confirmed) await signOut();
  };

  const handleNewToken = async () => {
    const confirmed = await showConfirm({
      title: 'Replace the token?',
      message:
        "The current token stops working on every device at once. Your passkeys and sign-ins stay. You'll need to save the new one.",
      variant: 'danger',
      confirmLabel: 'New token',
    });
    if (!confirmed) return;
    let token: string;
    try {
      ({ token } = await makeNewToken());
    } catch (error) {
      void showAlert({
        title: 'New token failed',
        message: userMessage(error, 'The token could not be replaced. Please try again.'),
        variant: 'danger',
      });
      return;
    }
    // This device carried the old token, which no longer works. The new one is stored at once,
    // so that closing the tab loses nothing.
    if (!byPasskey) storeAccountToken(token);
    setNewToken(token);
  };

  const handleDelete = async () => {
    const confirmed = await showConfirm({
      title: 'Delete this catalog?',
      message: `This permanently deletes the catalog with its ${things(account?.itemCount ?? 0)}, their photos and the AI statistics. The token stops working at once.`,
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
    // The start screen shows once the token is gone, and the sign-ins went with the account. The
    // URL goes to the home page, so that the next catalog opens there rather than in the deleted
    // one's Settings.
    closeCatalog();
    navigate(routes.home);
  };

  return (
    <div data-test-id="settings-account-section" className="flex flex-col gap-3">
      {newToken !== null && account ? (
        <SettingsNewTokenForm
          token={newToken}
          createdAt={account.createdAt}
          onDone={() => setNewToken(null)}
        />
      ) : byPasskey ? (
        <p data-test-id="settings-account-passkey-note">
          Signed in with a passkey. The token stays the key of last resort: it was shown when the
          catalog was created, and <span className="font-medium">New token</span> makes another.
        </p>
      ) : (
        <TokenField
          label="Token"
          value={accountToken}
          autoComplete="off"
          description="The key to this catalog, beside your passkeys. A lost token can't be recovered."
          testIdPrefix="settings-account-token"
        />
      )}

      {account ? (
        <p className="text-sm text-muted-foreground">
          Created{' '}
          <span data-test-id="settings-account-created">
            {dateFormat.format(account.createdAt)}
          </span>
          {' · '}
          <span data-test-id="settings-account-item-count">{things(account.itemCount)}</span>
        </p>
      ) : isError && !isFetching ? (
        <LoadError
          error={error}
          message="Couldn't load the account details."
          onRetry={() => void refetch()}
          testId="settings-account-error"
        />
      ) : (
        <div role="status" className="h-5 w-56 animate-pulse rounded-full bg-muted">
          <span className="sr-only">Loading…</span>
        </div>
      )}

      <div className="flex flex-wrap gap-3">
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => void handleSignOut()}
          data-test-id="settings-sign-out-button"
        >
          Sign out
        </Button>
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={!account || isReplacing || newToken !== null}
          onClick={() => void handleNewToken()}
          data-test-id="settings-new-token-button"
        >
          New token
        </Button>
        <Button
          type="button"
          variant="destructive"
          size="sm"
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
