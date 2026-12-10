import type React from 'react';
import { useState } from 'react';
import { userMessage } from '../../api/errors';
import { TextField } from '../../components/fields/TextField';
import { Button } from '../../components/ui/button';
import { readPasskeyOptions, registerPasskey } from './passkeysApi';
import { createPasskey, isCeremonyCancelled } from './webauthn';

// The API's limit of a passkey's name.
const MAX_LABEL_LENGTH = 40;

const ADD_FAILED_MESSAGE = "Couldn't add a passkey right now. Settings can add one later.";

/** A name for the passkey from the kind of device, which the person may change. */
const deviceLabel = (): string => {
  const agent = navigator.userAgent;
  if (/iPhone/.test(agent)) return 'iPhone';
  if (/iPad/.test(agent)) return 'iPad';
  if (/Android/.test(agent)) return 'Android';
  // An iPad asks for the Mac's site, with touch.
  if (/Macintosh/.test(agent)) return navigator.maxTouchPoints > 1 ? 'iPad' : 'Mac';
  if (/Windows/.test(agent)) return 'Windows';
  if (/CrOS/.test(agent)) return 'Chromebook';
  if (/Linux/.test(agent)) return 'Linux';
  return 'This device';
};

type PasskeyOfferProps = {
  // The new catalog's password, which confirms the addition as Settings asks for it.
  password: string;
  // Open the catalog, with or without a passkey.
  onDone: () => void;
};

/**
 * The step after *Create catalog* where the browser can make passkeys: *Add a passkey*, by the
 * name the person gives it, or *Not now*. The catalog's sign-in is open already, in its cookie, and
 * the catalog opens after either.
 */
const PasskeyOffer: React.FC<PasskeyOfferProps> = ({ password, onDone }) => {
  const [label, setLabel] = useState(deviceLabel);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState('');

  const handleAdd = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const name = label.trim();
    if (name === '') return;
    setError('');
    setAdding(true);
    try {
      const registration = await createPasskey((await readPasskeyOptions()).creation);
      await registerPasskey({ label: name, registration, password });
    } catch (failure) {
      setAdding(false);
      // A dismissed prompt leaves the offer as it was, with *Not now* beside it.
      if (!isCeremonyCancelled(failure)) setError(userMessage(failure, ADD_FAILED_MESSAGE));
      return;
    }
    onDone();
  };

  return (
    <form
      data-test-id="account-passkey-offer"
      className="flex flex-col gap-6"
      onSubmit={(event) => void handleAdd(event)}
    >
      <div>
        <h2 className="font-heading text-2xl font-medium">Add a passkey?</h2>
        <p className="mt-2 text-muted-foreground">
          A passkey signs you in with this device's unlock, such as a fingerprint or a face, and
          syncs through your password manager. If you forget the password, a passkey sets a new one.
        </p>
      </div>
      <TextField
        label="Name of the passkey"
        value={label}
        onChange={setLabel}
        maxLength={MAX_LABEL_LENGTH}
        disabled={adding}
        testId="account-passkey-offer-label-input"
      />
      <div className="flex flex-col gap-3">
        <Button
          type="submit"
          variant="heather"
          disabled={adding || label.trim() === ''}
          data-test-id="account-passkey-offer-add-button"
        >
          {adding ? 'Adding…' : 'Add a passkey'}
        </Button>
        <Button
          type="button"
          variant="ghost"
          onClick={onDone}
          disabled={adding}
          data-test-id="account-passkey-offer-skip-button"
        >
          Not now
        </Button>
      </div>
      {error && (
        <p
          role="alert"
          className="text-sm text-destructive"
          data-test-id="account-passkey-offer-error"
        >
          {error}
        </p>
      )}
    </form>
  );
};

export default PasskeyOffer;
