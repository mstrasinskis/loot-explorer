import type React from 'react';
import { useState } from 'react';
import type { components } from '../../api/schema.gen';
import { Button } from '../../components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '../../components/ui/dialog';
import { createDeviceCode } from './passkeysApi';
import { confirmationMessage, usePasskeyConfirmation } from './usePasskeyConfirmation';

type OneTimeCodeResponse = components['schemas']['OneTimeCodeResponse'];

const timeFormat = new Intl.DateTimeFormat(undefined, { timeStyle: 'short' });

/**
 * *Add a device*: a one-time code for a device that holds no passkey of the catalog, which a
 * passkey confirms. The dialog shows the code with the catalog's name and its expiry, ten minutes
 * on, and nothing keeps it after the dialog closes (ADR-0043).
 */
const AddDevice: React.FC = () => {
  const { confirmWithPasskey, confirmationDialogNode } = usePasskeyConfirmation();
  const [code, setCode] = useState<OneTimeCodeResponse | null>(null);

  const handleAdd = async () => {
    let given: OneTimeCodeResponse | null = null;
    const confirmed = await confirmWithPasskey({
      title: 'Add a device?',
      message:
        'Confirm with a passkey of this catalog, and this device shows a code for the new one. The code works once, for ten minutes, and signs no device out.',
      confirmLabel: 'Show a code',
      run: async (confirmation) => {
        given = await createDeviceCode(confirmation);
      },
      failureMessage: (failure) =>
        confirmationMessage(failure, "Couldn't make a code right now. Please try again."),
    });
    if (confirmed && given !== null) setCode(given);
  };

  return (
    <div className="flex flex-col gap-3 border-t border-border pt-4">
      <p className="text-sm text-muted-foreground">
        A phone or computer without a passkey of this catalog signs in with a code from here.
      </p>
      <div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => void handleAdd()}
          data-test-id="settings-add-device-button"
        >
          Add a device
        </Button>
      </div>
      {confirmationDialogNode}
      {code && (
        <Dialog open onOpenChange={(open) => !open && setCode(null)}>
          <DialogContent data-test-id="settings-device-code-dialog">
            <DialogHeader>
              <DialogTitle className="pr-10">A code for the new device</DialogTitle>
              <DialogDescription>
                On the new device, open Loot Explorer, choose Use a code, and type the catalog's
                name and this code. Type it on your own device alone: whoever has it can sign in.
              </DialogDescription>
            </DialogHeader>
            <dl className="flex flex-col gap-3">
              <div>
                <dt className="text-sm text-muted-foreground">Name</dt>
                <dd className="font-medium" data-test-id="settings-device-code-name">
                  {code.name}
                </dd>
              </div>
              <div>
                <dt className="text-sm text-muted-foreground">Code</dt>
                <dd
                  className="font-heading text-2xl font-medium select-all"
                  data-test-id="settings-device-code"
                >
                  {code.code}
                </dd>
              </div>
            </dl>
            <p className="text-sm text-muted-foreground" data-test-id="settings-device-code-expiry">
              It works once, until {timeFormat.format(code.expiresAt)}.
            </p>
            <DialogFooter>
              <Button
                type="button"
                onClick={() => setCode(null)}
                data-test-id="settings-device-code-done-button"
              >
                Done
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </div>
  );
};

export default AddDevice;
