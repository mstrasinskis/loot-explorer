import type { components } from '../api/schema.gen';

/** The catalog's categories, the contract's list. */
export type ItemCategory = components['schemas']['Item']['category'];

// Keyed by the contract's union, so a category missing here fails `tsc`.
export const ITEM_CATEGORY_LABELS: Record<ItemCategory, string> = {
  accessories: 'Accessories',
  bags: 'Bags & Luggage',
  cable: 'Cables & Power',
  care: 'Health & Beauty',
  cleaning: 'Utility & Cleaning',
  clothing: 'Clothing',
  electronics: 'Electronics',
  footwear: 'Footwear',
  furniture: 'Furniture',
  hobbies: 'Hobbies, Toys & Collectibles',
  home: 'Home',
  kitchen: 'Kitchen',
  mobility: 'Mobility & Protective Gear',
  paper: 'Books, Media & Paper',
  pets: 'Pets',
  sports: 'Sports & Outdoors',
  storage: 'Containers & Storage',
  textiles: 'Linens & Textiles',
  tools: 'Tools & Hardware',
  other: 'Other',
};

export const ITEM_CATEGORIES = Object.keys(ITEM_CATEGORY_LABELS) as ItemCategory[];
