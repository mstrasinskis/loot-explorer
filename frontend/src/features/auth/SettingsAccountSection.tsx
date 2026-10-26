import { useMutation } from '@tanstack/react-query';
import type React from 'react';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { closeCatalog, storeAccountToken } from './authState';
import LoadError from '../../components/app/LoadError';
import { Button } from '../../components/ui/button';
import { useAppDialog } from '../../hooks/useAppDialog';
import { routes } from '../../routes';
import { useUserStore } from '../../store';
import { things } from '../../utils/formatUtils';
import { deleteAccount, deleteToken, makeToken, signOut, useAccount } from './accountApi';
import { keyChangeMessage, sendConfirmed, withConfirmationNote } from './confirmation';
import TokenField from './TokenField';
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
  // Whether the catalog has a token. A passkey's sign-in learns it from the account, and until
  // then the section shows neither the note about the token nor its buttons.
  const hasToken = account ? account.hasToken : !byPasskey;
  // The token that *New token* or *Make a backup token* made, shown until the person says they
  // saved it.
  const [newToken, setNewToken] = useState<{ token: string; replaced: boolean } | null>(null);
  const { dialogNode, showAlert, showConfirm } = useAppDialog();
  // Each change of the keys, from a passkey's sign-in, waits for a passkey's confirmation, and
  // gives null when the person dismissed its prompt.
  const { mutateAsync: deleteCatalog, isPending: isDeleting } = useMutation({
    mutationFn: () => sendConfirmed(byPasskey, deleteAccount),
  });
  const { mutateAsync: makeNewToken, isPending: isMakingToken } = useMutation({
    mutationFn: () => sendConfirmed(byPasskey, makeToken),
  });
  const { mutateAsync: removeToken, isPending: isRemovingToken } = useMutation({
    mutationFn: () => sendConfirmed(byPasskey, deleteToken),
  });
  const navigate = useNavigate();

  const handleSignOut = async () => {
    const confirmed = await showConfirm({
      title: 'Sign out?',
      message: !byPasskey
        ? "This catalog can't be opened again without its token. Copy the token to a safe place first."
        : hasToken
          ? 'You can open the catalog again with a passkey or the token.'
          : 'You can open the catalog again with a passkey.',
      variant: 'danger',
      confirmLabel: 'Sign out',
    });
    if (confirmed) await signOut();
  };

  // *New token* replaces the token, and *Make a backup token* makes the first of a catalog that
  // has none.
  const handleMakeToken = async () => {
    const confirmed = await showConfirm(
      hasToken
        ? {
            title: 'Replace the token?',
            message: withConfirmationNote(
              "The current token stops working on every device at once. Your passkeys and sign-ins stay. You'll need to save the new one.",
              byPasskey,
            ),
            variant: 'danger',
            confirmLabel: 'New token',
          }
        : {
            title: 'Make a backup token?',
            message: withConfirmationNote(
              "The token opens the catalog beside your passkeys, in any browser. You'll need to save it.",
              byPasskey,
            ),
            confirmLabel: 'Make a token',
          },
    );
    if (!confirmed) return;
    let made: { token: string } | null;
    try {
      made = await makeNewToken();
    } catch (error) {
      void showAlert({
        title: hasToken ? 'New token failed' : 'Backup token failed',
        message: keyChangeMessage(
          error,
          hasToken
            ? 'The token could not be replaced. Please try again.'
            : 'The token could not be made. Please try again.',
        ),
        variant: 'danger',
      });
      return;
    }
    if (made === null) return;
    // This device carried the old token, which no longer works. The new one is stored at once,
    // so that closing the tab loses nothing.
    if (!byPasskey) storeAccountToken(made.token);
    setNewToken({ token: made.token, replaced: hasToken });
  };

  const handleRemoveToken = async () => {
    const confirmed = await showConfirm({
      title: 'Remove the token?',
      message: withConfirmationNote(
        'The token stops working. Your passkeys keep opening the catalog.',
        byPasskey,
      ),
      variant: 'danger',
      confirmLabel: 'Remove the token',
    });
    if (!confirmed) return;
    try {
      if ((await removeToken()) === null) return;
    } catch (error) {
      void showAlert({
        title: 'Remove failed',
        message: keyChangeMessage(error, 'The token could not be removed. Please try again.'),
        variant: 'danger',
      });
      return;
    }
    void refetch();
  };

  const handleDelete = async () => {
    const confirmed = await showConfirm({
      title: 'Delete this catalog?',
      message: withConfirmationNote(
        `This permanently deletes the catalog with its ${things(account?.itemCount ?? 0)}, their photos and the AI statistics. ${hasToken ? 'The token and the passkeys stop' : 'The passkeys stop'} working at once.`,
        byPasskey,
      ),
      variant: 'danger',
      confirmLabel: 'Delete catalog',
    });
    if (!confirmed) return;
    try {
      if ((await deleteCatalog()) === null) return;
    } catch (error) {
      console.error('Delete error:', error);
      void showAlert({
        title: 'Delete failed',
        message: keyChangeMessage(error, 'The catalog could not be deleted. Please try again.'),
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
          token={newToken.token}
          replaced={newToken.replaced}
          createdAt={account.createdAt}
          onDone={() => {
            setNewToken(null);
            // A backup token gives the catalog the token's state.
            if (!newToken.replaced) void refetch();
          }}
        />
      ) : byPasskey ? (
        account &&
        (account.hasToken ? (
          <p data-test-id="settings-account-passkey-note">
            Signed in with a passkey. The token stays the key of last resort: it was shown when it
            was made, and <span className="font-medium">New token</span> makes another.
          </p>
        ) : (
          <p data-test-id="settings-account-no-token-note">
            A passkey opens this catalog. A backup token is a second key, for a browser without
            passkeys and for the day the passkeys are lost.
          </p>
        ))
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
        {hasToken ? (
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={!account || isMakingToken || newToken !== null}
            onClick={() => void handleMakeToken()}
            data-test-id="settings-new-token-button"
          >
            New token
          </Button>
        ) : (
          account && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isMakingToken || newToken !== null}
              onClick={() => void handleMakeToken()}
              data-test-id="settings-make-token-button"
            >
              Make a backup token
            </Button>
          )
        )}
        {byPasskey && account?.hasToken && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={isRemovingToken || newToken !== null}
            onClick={() => void handleRemoveToken()}
            data-test-id="settings-remove-token-button"
          >
            Remove the token
          </Button>
        )}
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
