// The item list keeps its search in the state of its history entry, so that no query reaches a URL.
// An item opened from the list says so in its own entry's state, and its back button then returns
// to the list's entry, which brings the search back.

interface ItemListState {
  searchQuery: string;
}

interface ItemPageState {
  openedFromItemList: true;
}

export const toItemListState = (searchQuery: string): ItemListState => ({ searchQuery });

export const getItemListSearchQuery = (state: unknown): string | null => {
  const searchQuery = (state as Partial<ItemListState> | null)?.searchQuery;
  return typeof searchQuery === 'string' ? searchQuery : null;
};

export const ITEM_PAGE_STATE_FROM_LIST: ItemPageState = { openedFromItemList: true };

export const isItemOpenedFromList = (state: unknown): boolean =>
  (state as Partial<ItemPageState> | null)?.openedFromItemList === true;
