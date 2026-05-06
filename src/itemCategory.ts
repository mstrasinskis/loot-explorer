export const ITEM_CATEGORIES = [
  { key: 'clothing', label: 'Clothing & Footwear', icon: 'shirt', description: 'Everyday shirts, pants, dresses, coats, sport clothing, and shoes.' },
  { key: 'accessories', label: 'Accessories & Jewelry', icon: 'watch', description: 'Hats, belts, watches, sunglasses, scarves, gloves, and jewelry.' },
  { key: 'bags', label: 'Bags & Luggage', icon: 'briefcase', description: 'Purses, backpacks, suitcases, protective pouches, and cases.' },
  { key: 'electronics', label: 'Electronics', icon: 'tablet-smartphone', description: 'Phones, laptops, tablets, cameras, speakers, and headphones.' },
  { key: 'power', label: 'Cables & Power', icon: 'cable', description: 'Chargers, power strips, adapters, cables, batteries, and power banks.' },
  { key: 'kitchen', label: 'Kitchenware', icon: 'utensils', description: 'Pots, pans, plates, bowls, cutlery, mugs, and cooking utensils.' },
  { key: 'appliances', label: 'Appliances', icon: 'washing-machine', description: 'Fridges, washers, toasters, kettles, blenders, microwaves, and household machines.' },
  { key: 'furniture', label: 'Furniture', icon: 'armchair', description: 'Tables, chairs, beds, shelving, cabinets, and sofas.' },
  { key: 'decor', label: 'Home', icon: 'amphora', description: 'Art, vases, mirrors, candles, ornaments, live plants, plant pots, and decorative objects.' },
  { key: 'textiles', label: 'Textiles & Linens', icon: 'towel-rack', description: 'Bedding, towels, rugs, cushions, blankets, and curtains.' },
  { key: 'paper', label: 'Books, Media & Paper', icon: 'book-open', description: 'Books, magazines, notebooks, documents, vinyl records, DVDs, and stationery.' },
  { key: 'care', label: 'Personal Care & Health', icon: 'scan-heart', description: 'Makeup, toiletries, perfumes, medicine, first-aid items, and grooming tools.' },
  { key: 'cleaning', label: 'Cleaning & Laundry', icon: 'spray-can', description: 'Vacuums, mops, detergents, irons, laundry baskets, and laundry supplies.' },
  { key: 'hobbies', label: 'Hobbies, Toys & Collectibles', icon: 'fishing-rod', description: 'Musical instruments, art supplies, toys, board games, trading cards, models, and memorabilia.' },
  { key: 'sports', label: 'Sports & Outdoors', icon: 'dumbbell', description: 'Gym gear, balls, camping equipment, hiking gear, rain covers, and sport-specific equipment.' },
  { key: 'mobility', label: 'Mobility & Protective Gear', icon: 'bike', description: 'Helmets, bike locks, scooters, panniers, reflectors, car accessories, and motorcycle accessories.' },
  { key: 'tools', label: 'Tools & Hardware', icon: 'hammer', description: 'Hand tools, drills, screws, repair equipment, DIY supplies, garden tools, and hand trucks.' },
  { key: 'pets', label: 'Pets', icon: 'paw-print', description: 'Leashes, crates, pet beds, bowls, toys, carriers, and animal care items.' },
  { key: 'storage', label: 'Storage & Containers', icon: 'archive', description: 'Dust bags, empty boxes, plastic bins, baskets, organizers, and storage cases.' },
  { key: 'other', label: 'Other', icon: 'circle-help', description: 'Items that do not clearly fit into any of the above categories.' },
] as const

export type ItemCategory = typeof ITEM_CATEGORIES[number]['key']
export type ItemCategoryIconName = typeof ITEM_CATEGORIES[number]['icon']

export const DEFAULT_ITEM_CATEGORY: ItemCategory = 'other'

export const normalizeItemCategory = (value: unknown): ItemCategory => {
  if (typeof value === 'string' && ITEM_CATEGORIES.some((c) => c.key === value)) {
    return value as ItemCategory
  }
  return DEFAULT_ITEM_CATEGORY
}

export const getItemCategoryDetails = (key: ItemCategory) =>
  ITEM_CATEGORIES.find((c) => c.key === key)!

export const CATEGORY_SELECT_OPTIONS = ITEM_CATEGORIES.map((c) => ({
  value: c.key as ItemCategory,
  label: c.label,
}))
