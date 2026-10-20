import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Check, Copy } from 'lucide-react';
import type React from 'react';
import { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { signOut } from '../../api/authState';
import LoadError from '../../components/app/LoadError';
import { CheckboxField } from '../../components/fields/CheckboxField';
import { FieldShell } from '../../components/fields/FieldShell';
import { getDescribedBy } from '../../components/fields/fieldShared';
import { Button } from '../../components/ui/button';
import { Input } from '../../components/ui/input';
import { useAppDialog } from '../../hooks/useAppDialog';
import { routes } from '../../routes';
import { useUserStore } from '../../store';
import { things } from '../../utils/formatUtils';
import { deleteAccount, mcpServerUrl, updateAccount, useAccount } from '../account/accountApi';
import TokenField from '../account/TokenField';

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

type CopyStatus = 'idle' | 'copied' | 'selected';

const COPY_STATUS_TEXT: Record<CopyStatus, string> = {
  idle: '',
  copied: 'Copied.',
  selected: 'Selected. Press Ctrl+C or ⌘C to copy it.',
};

/** The address of the MCP server, to copy into an assistant's settings. */
const McpAddressField: React.FC = () => {
  const [copyStatus, setCopyStatus] = useState<CopyStatus>('idle');
  const inputRef = useRef<HTMLInputElement>(null);
  const address = mcpServerUrl();

  const copyAddress = async () => {
    try {
      // Missing outside secure contexts, such as plain HTTP from `npm run dev-host`.
      if (!navigator.clipboard) throw new Error('The Clipboard API is unavailable.');
      await navigator.clipboard.writeText(address);
      setCopyStatus('copied');
    } catch {
      inputRef.current?.select();
      setCopyStatus('selected');
    }
  };

  return (
    <FieldShell
      label="MCP server address"
      description="Give the assistant this address, with the token as its Bearer token. Its searches count in the AI statistics."
    >
      {({ id, descriptionId, errorId }) => (
        <>
          <div className="relative">
            <Input
              ref={inputRef}
              id={id}
              value={address}
              readOnly
              aria-describedby={getDescribedBy(descriptionId, errorId)}
              className="pr-12 font-mono"
              data-test-id="settings-mcp-address-input"
            />
            <div className="absolute inset-y-0 right-0.5 flex items-center">
              <Button
                type="button"
                variant="ghost"
                size="icon"
                aria-label="Copy address"
                onClick={() => void copyAddress()}
                data-test-id="settings-mcp-address-copy-button"
              >
                {copyStatus === 'copied' ? (
                  <Check aria-hidden="true" />
                ) : (
                  <Copy aria-hidden="true" />
                )}
              </Button>
            </div>
          </div>
          <p
            role="status"
            className="text-sm text-muted-foreground"
            data-test-id="settings-mcp-address-copy-status"
          >
            {COPY_STATUS_TEXT[copyStatus]}
          </p>
        </>
      )}
    </FieldShell>
  );
};

const SettingsAccountSection: React.FC = () => {
  // Never null here, because the start screen shows while no token is stored.
  const accountToken = useUserStore((state) => state.accountToken) ?? '';
  const { data: account, error, isError, isFetching, refetch } = useAccount();
  const { dialogNode, showAlert, showConfirm } = useAppDialog();
  const { mutateAsync: deleteCatalog, isPending: isDeleting } = useMutation({
    mutationFn: deleteAccount,
  });
  const queryClient = useQueryClient();
  const {
    mutate: switchMcp,
    isPending: isSwitching,
    isError: switchFailed,
  } = useMutation({
    mutationFn: (mcpEnabled: boolean) => updateAccount({ mcpEnabled }),
    onSuccess: (updated) => queryClient.setQueryData(['account'], updated),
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
    // The start screen shows once the token is gone. The URL goes to the home page, so that
    // the next catalog opens there rather than in the deleted one's Settings.
    signOut();
    navigate(routes.home);
  };

  return (
    <div data-test-id="settings-account-section" className="flex flex-col gap-3">
      <TokenField
        label="Token"
        value={accountToken}
        autoComplete="off"
        description="The only key to this catalog. A lost token can't be recovered."
        testIdPrefix="settings-account-token"
      />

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

      <CheckboxField
        label="Let AI assistants read this catalog over MCP"
        description="Claude Code and other assistants that speak MCP can then search the things and read their notes and functions, with the token as their key. They can change nothing."
        value={account?.mcpEnabled ?? false}
        onChange={switchMcp}
        disabled={!account || isSwitching}
        invalid={switchFailed}
        errorMessage="Couldn't save the setting. Please try again."
        testId="settings-mcp-checkbox"
      />
      {account?.mcpEnabled && <McpAddressField />}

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
