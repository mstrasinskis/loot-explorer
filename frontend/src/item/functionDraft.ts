import { v4 as uuidv4 } from 'uuid';
import type { ItemFunction } from './itemFunction';

/** A function in an editor: the text of its input, and the saved function it started as, if any. */
export type FunctionDraft = {
  // The row's React key, made once, so that a row keeps its input when the rows before it go
  key: string;
  text: string;
  original: ItemFunction | null;
};

/** An empty function, for an editor's "Add a function". */
export const newFunctionDraft = (): FunctionDraft => ({ key: uuidv4(), text: '', original: null });

/** The functions as an editor starts from them. */
export const buildFunctionDrafts = (functions: ItemFunction[]): FunctionDraft[] =>
  functions.map((fn) => ({ key: uuidv4(), text: fn.text, original: fn }));

/**
 * The functions as the API accepts them. A function whose text stayed is sent as it was, and a new
 * or changed text as the user's. A blank function is left out, and so is a repeat of an earlier
 * one, which the API refuses.
 */
export const applyFunctionDrafts = (drafts: FunctionDraft[]): ItemFunction[] => {
  const functions = new Map<string, ItemFunction>();
  for (const { text: input, original } of drafts) {
    const text = input.trim();
    if (text === '') continue;
    const fn: ItemFunction =
      original !== null && text === original.text ? original : { text, source: 'user' };
    if (!functions.has(text)) functions.set(text, fn);
  }
  return [...functions.values()];
};
