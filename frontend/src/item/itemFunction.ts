import type { components } from '../api/schema.gen';

/**
 * A function of an item as the app saves it, which is the API's input shape: what the item can do,
 * a short phrase, and who wrote it.
 */
export type ItemFunction = components['schemas']['FunctionInput'];

/** The most functions an item has, the item API's limit. */
export const MAX_ITEM_FUNCTIONS = 10;
