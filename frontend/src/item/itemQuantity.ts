// How many identical things one item may stand for, as the API allows. The item's price, upkeep
// and use are those of one of them.
export const MAX_ITEM_QUANTITY = 999;

const WHOLE_NUMBER = /^\d+$/;

/** Whether an input's text is a quantity that the API accepts: a whole number from 1 to the most. */
export const isItemQuantityInput = (value: string): boolean => {
  const text = value.trim();
  if (!WHOLE_NUMBER.test(text)) return false;
  const quantity = Number(text);
  return quantity >= 1 && quantity <= MAX_ITEM_QUANTITY;
};

/** The quantity as the cards and the tiles show it, such as `×3`. */
export const formatItemQuantity = (quantity: number): string => `×${quantity}`;
