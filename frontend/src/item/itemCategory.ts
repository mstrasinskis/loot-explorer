import type { components } from '../api/schema.gen';

/** The catalog's categories, the contract's list. */
export type ItemCategory = components['schemas']['Item']['category'];

// Keyed by the contract's union, so a category missing here fails `tsc`. The picker shows the
// categories in this order: by label, with Other last.
export const ITEM_CATEGORY_LABELS: Record<ItemCategory, string> = {
  accessories: 'Accessories',
  bags: 'Bags & Luggage',
  paper: 'Books, Media & Paper',
  cable: 'Cables & Power',
  clothing: 'Clothing',
  storage: 'Containers & Storage',
  electronics: 'Electronics',
  footwear: 'Footwear',
  furniture: 'Furniture',
  care: 'Health & Beauty',
  hobbies: 'Hobbies, Toys & Collectibles',
  home: 'Home',
  kitchen: 'Kitchen',
  textiles: 'Linens & Textiles',
  mobility: 'Mobility & Protective Gear',
  pets: 'Pets',
  sports: 'Sports & Outdoors',
  tools: 'Tools & Hardware',
  cleaning: 'Utility & Cleaning',
  other: 'Other',
};

export const ITEM_CATEGORIES = Object.keys(ITEM_CATEGORY_LABELS) as ItemCategory[];
