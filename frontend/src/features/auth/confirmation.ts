import { type ErrorCode, userMessage } from '../../api/errors';
import { type Confirmation, readConfirmationOptions } from './passkeysApi';
import { getAssertion, isCeremonyCancelled } from './webauthn';

const NO_PASSKEY_MESSAGE = 'No passkey can confirm this. Open the catalog with the token.';
const CONFIRM_FIRST_MESSAGE = 'Confirm it with your passkey first.';

// A confirmation that failed before the change was sent, whose `invalid_request` means that the
// catalog has no passkey, rather than a request that the server refused.
class ConfirmationError extends Error {
  constructor(cause: unknown) {
    super('No passkey confirmed the change of the keys', { cause });
    this.name = 'ConfirmationError';
  }
}

/**
 * Confirm a change of the catalog's keys with one of its passkeys, as a passkey's sign-in must: the
 * assertion's JSON, which the request carries as `confirmation`, or null when the person dismissed
 * the prompt, which leaves the change undone.
 */
export const confirmWithPasskey = async (): Promise<Confirmation | null> => {
  try {
    const { request } = await readConfirmationOptions();
    return (await getAssertion(request)).assertion;
  } catch (error) {
    if (isCeremonyCancelled(error)) return null;
    throw new ConfirmationError(error);
  }
};

/**
 * Send a change of the keys: with a passkey's confirmation from a passkey's sign-in, and without
 * one from the token. Null when the person dismissed the prompt, and nothing was sent.
 */
export const sendConfirmed = async <T>(
  byPasskey: boolean,
  send: (confirmation?: Confirmation) => Promise<T>,
): Promise<T | null> => {
  if (!byPasskey) return send();
  const confirmation = await confirmWithPasskey();
  return confirmation === null ? null : send(confirmation);
};

/** The message of a change's confirmation dialog, which says when a passkey will confirm it. */
export const withConfirmationNote = (message: string, byPasskey: boolean): string =>
  byPasskey ? `${message} Your passkey confirms it.` : message;

/**
 * The text of a change of the keys that failed, in its confirmation or in its request, through
 * `userMessage()`, with the feature's `messages` for the request's codes.
 */
export const keyChangeMessage = (
  error: unknown,
  fallback: string,
  messages: Partial<Record<ErrorCode, string>> = {},
): string =>
  error instanceof ConfirmationError
    ? userMessage(error.cause, fallback, { invalid_request: NO_PASSKEY_MESSAGE })
    : userMessage(error, fallback, { confirmation_required: CONFIRM_FIRST_MESSAGE, ...messages });
