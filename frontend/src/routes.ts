export const routes = {
  home: '/',
  item: (id: string) => `/item/${id}`,
  trial: (id: string) => `/trial/${id}`,
  capture: '/capture',
  settings: '/settings',
  decluttering: '/decluttering',
  declutteringSession: (id: string) => `/decluttering/sessions/${id}`,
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
