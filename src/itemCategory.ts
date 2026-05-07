export const ITEM_CATEGORIES = [
  {
    key: "accessories",
    label: "Accessories",
    icon: "watch",
    description:
      "Hats, belts, watches, sunglasses, eyeglasses, scarves, gloves, wallets, umbrellas, and jewelry.",
    prompt:
      "Identify wearable accessories that are not primary clothing garments or shoes. Look for items like jewelry, watches, eyewear, hats, belts, wallets, umbrellas, and cold-weather accessories (scarves/gloves).",
  },
  {
    key: "bags",
    label: "Bags & Luggage",
    icon: "briefcase",
    description: "Purses, backpacks, suitcases, protective pouches, and cases.",
    prompt:
      "Identify items designed for carrying personal belongings. Look for visual cues like straps, handles, zippers, and compartments. Includes luggage, backpacks, purses, and protective carrying cases.",
  },
  {
    key: "cable",
    label: "Cables & Power",
    icon: "cable",
    description:
      "Chargers, power strips, adapters, cables, batteries, and power banks.",
    prompt:
      "Identify electrical power and connectivity accessories. Look for wires, plugs, USB ports, power strips, batteries, and portable power banks. Exclude the actual electronic devices they connect to.",
  },
  {
    key: "care",
    label: "Health & Beauty",
    icon: "scan-heart",
    description:
      "Medicine, makeup, toiletries, perfumes, first-aid items, and grooming tools.",
    prompt:
      "Identify personal hygiene, medical, and cosmetic items. Look for medicine bottles, makeup palettes, tubes, perfume bottles, grooming clippers, and first-aid supplies. Differentiate from cleaning chemicals by looking for body/skin-safe context.",
  },
  {
    key: "cleaning",
    label: "Utility & Cleaning",
    icon: "spray-can",
    description:
      "Vacuums, mops, detergents, irons, laundry baskets, and laundry supplies.",
    prompt:
      "Identify items used for household cleaning and laundry tasks. Look for vacuums, mops, chemical spray bottles, irons, laundry baskets, and detergent boxes/jugs. Differentiate sprays from personal care by looking for household/industrial branding.",
  },
  {
    key: "clothing",
    label: "Clothing",
    icon: "shirt",
    description:
      "Everyday shirts, pants, dresses, and coats (excludes sport-specific apparel).",
    prompt:
      "Identify everyday wearable fabric garments like shirts, pants, dresses, jackets, and coats. Exclude any footwear and explicitly exclude athletic/gym wear (e.g., spandex, running shorts, team jerseys).",
  },
  {
    key: "electronics",
    label: "Electronics",
    icon: "tablet-smartphone",
    description: "Phones, laptops, tablets, cameras, speakers, and headphones.",
    prompt:
      "Identify personal consumer electronics and tech gadgets. Look for screens, lenses, buttons, and electronic interfaces. Includes phones, computers, audio equipment, and cameras. Exclude large household appliances.",
  },
  {
    key: "footwear",
    label: "Footwear",
    icon: "sport-shoe",
    description:
      "All casual shoes, boots, sandals, formal shoes, sneakers, and sport shoes.",
    prompt:
      "Identify all types of footwear meant to be worn on the feet. Includes sneakers, athletic shoes, boots, heels, sandals, and formal shoes. Look for soles, laces, and distinct shoe silhouettes.",
  },
  {
    key: "furniture",
    label: "Furniture",
    icon: "armchair",
    description: "Tables, chairs, beds, shelving, cabinets, and sofas.",
    prompt:
      "Identify large, standalone household items used to support human activity or hold objects. Look for structural pieces like beds, sofas, chairs, tables, desks, and shelving units.",
  },
  {
    key: "hobbies",
    label: "Hobbies, Toys & Collectibles",
    icon: "fishing-rod",
    description:
      "Musical instruments, art supplies, toys, board games, trading cards, models, and memorabilia.",
    prompt:
      "Identify items used for leisure, creativity, play, or collecting. Look for children's toys, board games, musical instruments (guitars, keyboards), art supplies (paints, brushes), and collectible items like trading cards or display models.",
  },
  {
    key: "home",
    label: "Home",
    icon: "amphora",
    description:
      "Art, vases, mirrors, candles, ornaments, live plants, plant pots, holiday decor, and decorative objects.",
    prompt:
      "Identify items primarily used for household aesthetics and decoration. Look for framed artwork, mirrors, vases, candles, live indoor plants, ceramic plant pots, and seasonal/holiday decorations.",
  },
  {
    key: "kitchen",
    label: "Kitchen",
    icon: "utensils",
    description:
      "Pots, pans, plates, cutlery, mugs, cooking utensils, appliances, pantry items, beverages, and all cooking or household machines.",
    prompt:
      "Identify items associated with food storage, preparation, and consumption. Look for cookware, dishes, utensils, large appliances (fridges, washers), small appliances (toasters, blenders), and consumable food/beverage items.",
  },
  {
    key: "mobility",
    label: "Mobility & Protective Gear",
    icon: "bike",
    description:
      "Cars, scooters, bicycles, and all vehicle accessories like helmets, bike locks, panniers, reflectors, car accessories, and spare parts.",
    prompt:
      "Identify modes of transportation, their accessories, and associated protective gear. Look for cars, motorcycles, bicycles, scooters, crash helmets, vehicle spare parts (filters, wipers), and bike locks.",
  },
  {
    key: "paper",
    label: "Books, Media & Paper",
    icon: "book-open",
    description:
      "Books, magazines, notebooks, documents, vinyl records, DVDs, and stationery.",
    prompt:
      "Identify reading materials, physical media, and writing supplies. Look for bound books, magazines, paper documents, notebooks, pens, vinyl records, and optical discs (DVDs/CDs).",
  },
  {
    key: "pets",
    label: "Pets",
    icon: "paw-print",
    description:
      "Leashes, crates, pet beds, bowls, toys, carriers, and animal care items.",
    prompt:
      "Identify items specifically designed for the care, housing, or entertainment of animals. Look for dog leashes, pet food bowls, animal crates, soft pet beds, and pet-specific toys.",
  },
  {
    key: "sports",
    label: "Sports & Outdoors",
    icon: "dumbbell",
    description:
      "Gym gear, balls, camping equipment, hiking gear, rain covers, and sport-specific equipment.",
    prompt:
      "Identify functional athletic gear, activewear, and outdoor recreation equipment. Look for gym shorts, athletic clothing, dumbbells, sports balls, tents, hiking poles, and protective outdoor covers. Exclude sport shoes (they go to Footwear).",
  },
  {
    key: "storage",
    label: "Containers & Storage",
    icon: "archive",
    description:
      "Dust bags, empty boxes, plastic bins, baskets, organizers, and storage cases.",
    prompt:
      "Identify utilitarian items designed solely to hold, organize, or package other items. Look for empty cardboard boxes, clear plastic bins, fabric dust bags, drawer organizers, and storage crates.",
  },
  {
    key: "textiles",
    label: "Linens & Textiles",
    icon: "towel-rack",
    description: "Bedding, towels, rugs, cushions, blankets, and curtains.",
    prompt:
      "Identify non-wearable fabric goods used throughout the home. Look for sheets, pillows, blankets, towels, floor rugs, and window curtains. Exclude wearable clothing.",
  },
  {
    key: "tools",
    label: "Tools & Hardware",
    icon: "hammer",
    description:
      "Hand tools, drills, screws, repair equipment, DIY supplies, garden tools, safety equipment, and hand trucks.",
    prompt:
      "Identify equipment used for DIY, repairs, maintenance, and yard work. Look for hand tools (hammers, wrenches), power tools (drills), hardware (screws, nails), garden shovels, fire extinguishers, and hand trucks.",
  },
  {
    key: "other",
    label: "Other",
    icon: "circle-help",
    description:
      "Items that do not clearly fit into any of the above categories.",
    prompt:
      "Use this category exclusively as a fallback. Assign this only if the visual characteristics and functional context of the item completely fail to match any of the other 19 defined categories.",
  },
] as const;

export type ItemCategory = (typeof ITEM_CATEGORIES)[number]["key"];
export type ItemCategoryIconName = (typeof ITEM_CATEGORIES)[number]["icon"];

export const DEFAULT_ITEM_CATEGORY: ItemCategory = "other";

export const normalizeItemCategory = (value: unknown): ItemCategory => {
  if (
    typeof value === "string" &&
    ITEM_CATEGORIES.some((c) => c.key === value)
  ) {
    return value as ItemCategory;
  }
  return DEFAULT_ITEM_CATEGORY;
};

export const getItemCategoryDetails = (key: ItemCategory) =>
  ITEM_CATEGORIES.find((c) => c.key === key)!;

export const CATEGORY_SELECT_OPTIONS = ITEM_CATEGORIES.map((c) => ({
  value: c.key as ItemCategory,
  label: c.label,
}));
