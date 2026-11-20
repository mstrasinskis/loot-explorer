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
import ChangePasswordForm from './ChangePasswordForm';
import { confirmedChangeMessage } from './passwords';
import { usePasswordDialog } from './usePasswordDialog';

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

/**
 * The Account section of Settings: the catalog's name, when it was created and how many things
 * it holds, *Change password*, *Sign out*, *Sign out everywhere* and *Delete catalog*.
 */
const SettingsAccountSection: React.FC = () => {
  const { data: account, error, isError, isFetching, refetch } = useAccount();
  const [changingPassword, setChangingPassword] = useState(false);
  const [passwordChanged, setPasswordChanged] = useState(false);
  const [endingSignIns, setEndingSignIns] = useState(false);
  const { dialogNode, showAlert, showConfirm } = useAppDialog();
  const { confirmWithPassword, passwordDialogNode } = usePasswordDialog();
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
        'Every device signed in to this catalog is signed out, this one too. The password and the passkeys sign in again.',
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
    const deleted = await confirmWithPassword({
      title: 'Delete this catalog?',
      message: `This permanently deletes the catalog with its ${things(account?.itemCount ?? 0)}, their photos and the AI statistics. Every device is signed out at once. Enter your password to confirm.`,
      variant: 'danger',
      confirmLabel: 'Delete catalog',
      run: deleteAccount,
      failureMessage: (failure) =>
        confirmedChangeMessage(failure, 'The catalog could not be deleted. Please try again.'),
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

      {changingPassword ? (
        <ChangePasswordForm
          onDone={() => {
            setChangingPassword(false);
            setPasswordChanged(true);
          }}
          onCancel={() => setChangingPassword(false)}
        />
      ) : (
        passwordChanged && (
          <p
            role="status"
            className="text-sm text-muted-foreground"
            data-test-id="settings-password-changed"
          >
            Password changed. Your other devices sign in again with the new one.
          </p>
        )
      )}

      <div className="flex flex-wrap gap-3">
        {!changingPassword && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => {
              setPasswordChanged(false);
              setChangingPassword(true);
            }}
            data-test-id="settings-change-password-button"
          >
            Change password
          </Button>
        )}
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
      {passwordDialogNode}
    </div>
  );
};

export default SettingsAccountSection;
