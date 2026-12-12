import type React from 'react';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { closeCatalog } from './authState';
import { userMessage } from '../../api/errors';
import LoadError from '../../components/app/LoadError';
import { Button } from '../../components/ui/button';
import { useAppDialog } from '../../hooks/useAppDialog';
import { routes } from '../../routes';
import { things } from '../../utils/formatUtils';
import { deleteAccount, endAllSignIns, signOut, useAccount } from './accountApi';
import { confirmationMessage, usePasskeyConfirmation } from './usePasskeyConfirmation';

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

/**
 * The Account section of Settings: the catalog's name, when it was created and how many things
 * it holds, *Sign out*, *Sign out everywhere* and *Delete catalog*, which a passkey confirms.
 */
const SettingsAccountSection: React.FC = () => {
  const { data: account, error, isError, isFetching, refetch } = useAccount();
  const [endingSignIns, setEndingSignIns] = useState(false);
  const { dialogNode, showAlert, showConfirm } = useAppDialog();
  const { confirmWithPasskey, confirmationDialogNode } = usePasskeyConfirmation();
  const navigate = useNavigate();

  // The URL goes to the home page, so that the catalog opens there next time rather than in
  // Settings.
  const leave = () => {
    closeCatalog();
    navigate(routes.home);
  };

  const handleSignOutEverywhere = async () => {
    const confirmed = await showConfirm({
      title: 'Sign out everywhere?',
      message:
        'Every device signed in to this catalog is signed out, this one too. The passkeys sign in again.',
      variant: 'danger',
      confirmLabel: 'Sign out everywhere',
    });
    if (!confirmed) return;
    setEndingSignIns(true);
    try {
      await endAllSignIns();
    } catch (endFailure) {
      setEndingSignIns(false);
      void showAlert({
        title: 'Sign out failed',
        message: userMessage(endFailure, 'The devices could not be signed out. Please try again.'),
        variant: 'danger',
      });
      return;
    }
    leave();
  };

  const handleDelete = async () => {
    const deleted = await confirmWithPasskey({
      title: 'Delete this catalog?',
      message: `This permanently deletes the catalog with its ${things(account?.itemCount ?? 0)}, their photos, the AI statistics and the passkeys. Every device is signed out at once. Confirm with a passkey of the catalog.`,
      variant: 'danger',
      confirmLabel: 'Delete catalog',
      run: deleteAccount,
      failureMessage: (failure) =>
        confirmationMessage(failure, 'The catalog could not be deleted. Please try again.'),
    });
    // The sign-ins went with the account.
    if (deleted) leave();
  };

  return (
    <div data-test-id="settings-account-section" className="flex flex-col gap-3">
      {account ? (
        <>
          <p>
            Signed in as{' '}
            <span className="font-medium" data-test-id="settings-account-name">
              {account.name}
            </span>
          </p>
          <p className="text-sm text-muted-foreground">
            Created{' '}
            <span data-test-id="settings-account-created">
              {dateFormat.format(account.createdAt)}
            </span>
            {' · '}
            <span data-test-id="settings-account-item-count">{things(account.itemCount)}</span>
          </p>
        </>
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
          onClick={() => void signOut()}
          data-test-id="settings-sign-out-button"
        >
          Sign out
        </Button>
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={endingSignIns}
          onClick={() => void handleSignOutEverywhere()}
          data-test-id="settings-sign-out-everywhere-button"
        >
          Sign out everywhere
        </Button>
        <Button
          type="button"
          variant="destructive"
          size="sm"
          disabled={!account}
          onClick={() => void handleDelete()}
          data-test-id="settings-delete-account-button"
        >
          Delete catalog
        </Button>
      </div>
      {dialogNode}
      {confirmationDialogNode}
    </div>
  );
};

export default SettingsAccountSection;
