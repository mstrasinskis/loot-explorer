// The API's bounds of a catalog's name, counted in characters as the server counts them.
const MIN_NAME_LENGTH = 3;
export const MAX_NAME_LENGTH = 40;

const characters = (text: string): number => Array.from(text).length;

/** The problem of a new catalog's name, already trimmed, or an empty string. */
export const nameProblem = (name: string): string =>
  characters(name) < MIN_NAME_LENGTH || characters(name) > MAX_NAME_LENGTH
    ? `A name has ${MIN_NAME_LENGTH} to ${MAX_NAME_LENGTH} characters.`
    : '';
