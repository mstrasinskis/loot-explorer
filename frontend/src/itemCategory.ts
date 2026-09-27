export const ITEM_CATEGORIES = [
  {
    key: 'accessories',
    label: 'Accessories',
    icon: 'watch',
    description:
      'Hats, belts, watches, sunglasses, eyeglasses, scarves, gloves, wallets, umbrellas, and jewelry.',
  },
  {
    key: 'bags',
    label: 'Bags & Luggage',
    icon: 'briefcase',
    description: 'Purses, backpacks, suitcases, protective pouches, and cases.',
  },
  {
    key: 'cable',
    label: 'Cables & Power',
    icon: 'cable',
    description: 'Chargers, power strips, adapters, cables, batteries, and power banks.',
  },
  {
    key: 'care',
    label: 'Health & Beauty',
    icon: 'scan-heart',
    description: 'Medicine, makeup, toiletries, perfumes, first-aid items, and grooming tools.',
  },
  {
    key: 'cleaning',
    label: 'Utility & Cleaning',
    icon: 'spray-can',
    description: 'Vacuums, mops, detergents, irons, laundry baskets, and laundry supplies.',
  },
  {
    key: 'clothing',
    label: 'Clothing',
    icon: 'shirt',
    description: 'Everyday shirts, pants, dresses, and coats (excludes sport-specific apparel).',
  },
  {
    key: 'electronics',
    label: 'Electronics',
    icon: 'tablet-smartphone',
    description: 'Phones, laptops, tablets, cameras, speakers, and headphones.',
  },
  {
    key: 'footwear',
    label: 'Footwear',
    icon: 'sport-shoe',
    description: 'All casual shoes, boots, sandals, formal shoes, sneakers, and sport shoes.',
  },
  {
    key: 'furniture',
    label: 'Furniture',
    icon: 'armchair',
    description: 'Tables, chairs, beds, shelving, cabinets, and sofas.',
  },
  {
    key: 'hobbies',
    label: 'Hobbies, Toys & Collectibles',
    icon: 'fishing-rod',
    description:
      'Musical instruments, art supplies, toys, board games, trading cards, models, and memorabilia.',
  },
  {
    key: 'home',
    label: 'Home',
    icon: 'amphora',
    description:
      'Art, vases, mirrors, candles, ornaments, live plants, plant pots, holiday decor, and decorative objects.',
  },
  {
    key: 'kitchen',
    label: 'Kitchen',
    icon: 'utensils',
    description:
      'Pots, pans, plates, cutlery, mugs, cooking utensils, appliances, pantry items, beverages, and all cooking or household machines.',
  },
  {
    key: 'mobility',
    label: 'Mobility & Protective Gear',
    icon: 'bike',
    description:
      'Cars, scooters, bicycles, and all vehicle accessories like helmets, bike locks, panniers, reflectors, car accessories, and spare parts.',
  },
  {
    key: 'paper',
    label: 'Books, Media & Paper',
    icon: 'book-open',
    description: 'Books, magazines, notebooks, documents, vinyl records, DVDs, and stationery.',
  },
  {
    key: 'pets',
    label: 'Pets',
    icon: 'paw-print',
    description: 'Leashes, crates, pet beds, bowls, toys, carriers, and animal care items.',
  },
  {
    key: 'sports',
    label: 'Sports & Outdoors',
    icon: 'dumbbell',
    description:
      'Gym gear, balls, camping equipment, hiking gear, rain covers, and sport-specific equipment.',
  },
  {
    key: 'storage',
    label: 'Containers & Storage',
    icon: 'archive',
    description: 'Dust bags, empty boxes, plastic bins, baskets, organizers, and storage cases.',
  },
  {
    key: 'textiles',
    label: 'Linens & Textiles',
    icon: 'towel-rack',
    description: 'Bedding, towels, rugs, cushions, blankets, and curtains.',
  },
  {
    key: 'tools',
    label: 'Tools & Hardware',
    icon: 'hammer',
    description:
      'Hand tools, drills, screws, repair equipment, DIY supplies, garden tools, safety equipment, and hand trucks.',
  },
  {
    key: 'other',
    label: 'Other',
    icon: 'circle-help',
    description: 'Items that do not clearly fit into any of the above categories.',
  },
] as const;

export type ItemCategory = (typeof ITEM_CATEGORIES)[number]['key'];
export type ItemCategoryIconName = (typeof ITEM_CATEGORIES)[number]['icon'];

export const DEFAULT_ITEM_CATEGORY: ItemCategory = 'other';

export const normalizeItemCategory = (value: unknown): ItemCategory => {
  if (typeof value === 'string' && ITEM_CATEGORIES.some((c) => c.key === value)) {
    return value as ItemCategory;
  }
  return DEFAULT_ITEM_CATEGORY;
};

export const getItemCategoryDetails = (key: ItemCategory) =>
  ITEM_CATEGORIES.find((c) => c.key === key) as (typeof ITEM_CATEGORIES)[number];

export const CATEGORY_SELECT_OPTIONS = ITEM_CATEGORIES.map((c) => ({
  value: c.key as ItemCategory,
  label: c.label,
}));
