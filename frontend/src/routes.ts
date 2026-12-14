export const routes = {
  home: '/',
  item: (id: string) => `/item/${id}`,
  catalog: '/things',
  catalogItem: (id: string) => `/things/${id}`,
  capture: '/capture',
  settings: '/settings',
  beforeYouBuy: '/before-you-buy',
  beforeYouBuySession: (id: string) => `/before-you-buy/sessions/${id}`,
} as const;

/** What a link to an item carries in `location.state`: the items to page through, in order. */
export type ItemLocationState = { itemIds: string[] };

export const itemLocationState = (itemIds: string[]): ItemLocationState => ({ itemIds });

/** The item IDs in `location.state`, or none when the item was opened by its URL. */
export const readItemIds = (state: unknown): string[] => {
  const itemIds = (state as Partial<ItemLocationState> | null | undefined)?.itemIds;
  return Array.isArray(itemIds) && itemIds.every((id) => typeof id === 'string') ? itemIds : [];
};

/** An item that the capture review saved, named as it was saved. */
export type AddedItem = { id: string; name: string };

/**
 * What the way home from the capture review carries in `location.state`: the items it saved, and
 * what the capture's billed requests cost in cents.
 */
export type HomeLocationState = { addedItems: AddedItem[]; costCents: number };

export const homeLocationState = (
  addedItems: AddedItem[],
  costCents: number,
): HomeLocationState => ({ addedItems, costCents });

/**
 * The items that the capture review saved, none when home was opened otherwise, and what the
 * capture cost, null when the state does not say.
 */
export const readAddedItems = (
  state: unknown,
): { items: AddedItem[]; costCents: number | null } => {
  const { addedItems, costCents } = (state as Partial<HomeLocationState> | null | undefined) ?? {};
  const items =
    Array.isArray(addedItems) &&
    addedItems.every((item) => typeof item?.id === 'string' && typeof item?.name === 'string')
      ? addedItems
      : [];
  return { items, costCents: typeof costCents === 'number' ? costCents : null };
};

/**
 * What *Ask about it* on an item's card adds to `location.state`: the item's name, which the
 * chat's message then starts with, beside what the state already held, such as the items to page
 * through.
 */
export type AskAboutState = { askAbout: string };

export const askAboutState = (name: string, state: unknown): AskAboutState => ({
  ...(typeof state === 'object' && state !== null ? state : {}),
  askAbout: name,
});

/** The item's name that *Ask about it* left in `location.state`, or null. */
export const readAskAbout = (state: unknown): string | null => {
  const name = (state as Partial<AskAboutState> | null | undefined)?.askAbout;
  return typeof name === 'string' ? name : null;
};

/** `location.state` without what *Ask about it* added. */
export const withoutAskAbout = (state: unknown): unknown => {
  if (typeof state !== 'object' || state === null || !('askAbout' in state)) return state;
  const { askAbout: _, ...rest } = state as AskAboutState;
  return Object.keys(rest).length > 0 ? rest : null;
};
