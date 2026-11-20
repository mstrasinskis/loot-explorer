import { userMessage } from '../../api/errors';

// The API's bounds of a catalog's name and password, counted in characters as the server counts
// them.
const MIN_NAME_LENGTH = 3;
export const MAX_NAME_LENGTH = 40;
const MIN_PASSWORD_LENGTH = 12;
export const MAX_PASSWORD_LENGTH = 128;

const WRONG_PASSWORD_MESSAGE = "This isn't the catalog's password.";
export const TOO_MANY_GUESSES_MESSAGE =
  'Too many wrong passwords in a row. Wait a few minutes and try again.';

const characters = (text: string): number => Array.from(text).length;

/** The problem of a new catalog's name, already trimmed, or an empty string. */
export const nameProblem = (name: string): string =>
  characters(name) < MIN_NAME_LENGTH || characters(name) > MAX_NAME_LENGTH
    ? `A name has ${MIN_NAME_LENGTH} to ${MAX_NAME_LENGTH} characters.`
    : '';

/** The problem of a new password, or an empty string. Nothing else limits its characters. */
export const newPasswordProblem = (password: string): string =>
  characters(password) < MIN_PASSWORD_LENGTH || characters(password) > MAX_PASSWORD_LENGTH
    ? `A password has ${MIN_PASSWORD_LENGTH} to ${MAX_PASSWORD_LENGTH} characters.`
    : '';

/** The problem of the password typed again, or an empty string. */
export const repeatProblem = (password: string, again: string): string =>
  password === again ? '' : "The two passwords don't match.";

/**
 * The text of a failed change that the current password confirms: a wrong password, too many of
 * them, or else `fallback` beside the feature's texts.
 */
export const confirmedChangeMessage = (
  error: unknown,
  fallback: string,
  messages: Parameters<typeof userMessage>[2] = {},
): string =>
  userMessage(error, fallback, {
    invalid_password: WRONG_PASSWORD_MESSAGE,
    rate_limited: TOO_MANY_GUESSES_MESSAGE,
    ...messages,
  });
