"""Recognition enums, defaults and limits.

The enums and defaults come from the TypeScript frontend. The backend owns these values. The
frontend keeps display labels and icons.
"""

from typing import Literal, get_args

Category = Literal[
    "accessories",
    "bags",
    "cable",
    "care",
    "cleaning",
    "clothing",
    "electronics",
    "footwear",
    "furniture",
    "hobbies",
    "home",
    "kitchen",
    "mobility",
    "paper",
    "pets",
    "sports",
    "storage",
    "textiles",
    "tools",
    "other",
]
Color = Literal[
    "red",
    "orange",
    "yellow",
    "green",
    "blue",
    "purple",
    "pink",
    "brown",
    "navy",
    "olive",
    "maroon",
    "black",
    "white",
    "gray",
    "beige",
    "silver",
    "gold",
    "rose gold",
    "transparent",
    "black and white",
    "multicolor",
]
Material = Literal[
    "plastic",
    "metal",
    "glass",
    "wood",
    "ceramic",
    "paper",
    "rubber",
    "leather",
    "cotton",
    "wool",
    "canvas",
    "synthetic",
    "mixed",
]
Size = Literal["XS", "S", "M", "L", "XL"]
Orientation = Literal["horizontal", "vertical", "diagonal-forward", "diagonal-backward", "neutral"]
Compressibility = Literal["high", "medium", "none"]
SafetyReason = Literal["sensitive_content", "low_confidence", "unsupported_content"]

CATEGORIES: tuple[Category, ...] = get_args(Category)
COLORS: tuple[Color, ...] = get_args(Color)
MATERIALS: tuple[Material, ...] = get_args(Material)
SIZES: tuple[Size, ...] = get_args(Size)
ORIENTATIONS: tuple[Orientation, ...] = get_args(Orientation)
COMPRESSIBILITY_VALUES: tuple[Compressibility, ...] = get_args(Compressibility)
SAFETY_REASONS: tuple[SafetyReason, ...] = get_args(SafetyReason)

# Unknown enum values become these defaults instead of failing validation.
DEFAULT_CATEGORY: Category = "other"
DEFAULT_SIZE: Size = "M"
DEFAULT_COLOR: Color = "multicolor"
DEFAULT_MATERIAL: Material = "mixed"
DEFAULT_ORIENTATION: Orientation = "neutral"
DEFAULT_COMPRESSIBILITY: Compressibility = "none"

# The label and hint of each category, in CATEGORIES order. They can change without touching
# the frontend's display labels. The embedding text in app/search/template.py holds the label
# too, so a label change also raises its TEMPLATE_VERSION.
CATEGORY_PROMPT_HINTS: dict[Category, tuple[str, str]] = {
    "accessories": (
        "Accessories",
        "Identify wearable accessories that are not primary clothing garments or shoes. Look for items like jewelry, watches, eyewear, hats, belts, wallets, umbrellas, and cold-weather accessories (scarves/gloves).",
    ),
    "bags": (
        "Bags & Luggage",
        "Identify items designed for carrying personal belongings. Look for visual cues like straps, handles, zippers, and compartments. Includes luggage, backpacks, purses, and protective carrying cases.",
    ),
    "cable": (
        "Cables & Power",
        "Identify electrical power and connectivity accessories. Look for wires, plugs, USB ports, power strips, batteries, and portable power banks. Exclude the actual electronic devices they connect to.",
    ),
    "care": (
        "Health & Beauty",
        "Identify personal hygiene, medical, and cosmetic items. Look for medicine bottles, makeup palettes, tubes, perfume bottles, grooming clippers, and first-aid supplies. Differentiate from cleaning chemicals by looking for body/skin-safe context.",
    ),
    "cleaning": (
        "Utility & Cleaning",
        "Identify items used for household cleaning and laundry tasks. Look for vacuums, mops, chemical spray bottles, irons, laundry baskets, and detergent boxes/jugs. Differentiate sprays from personal care by looking for household/industrial branding.",
    ),
    "clothing": (
        "Clothing",
        "Identify everyday wearable fabric garments like shirts, pants, dresses, jackets, and coats. Exclude any footwear and explicitly exclude athletic/gym wear (e.g., spandex, running shorts, team jerseys).",
    ),
    "electronics": (
        "Electronics",
        "Identify personal consumer electronics and tech gadgets. Look for screens, lenses, buttons, and electronic interfaces. Includes phones, computers, audio equipment, and cameras. Exclude large household appliances.",
    ),
    "footwear": (
        "Footwear",
        "Identify all types of footwear meant to be worn on the feet. Includes sneakers, athletic shoes, boots, heels, sandals, and formal shoes. Look for soles, laces, and distinct shoe silhouettes.",
    ),
    "furniture": (
        "Furniture",
        "Identify large, standalone household items used to support human activity or hold objects. Look for structural pieces like beds, sofas, chairs, tables, desks, and shelving units.",
    ),
    "hobbies": (
        "Hobbies, Toys & Collectibles",
        "Identify items used for leisure, creativity, play, or collecting. Look for children's toys, board games, musical instruments (guitars, keyboards), art supplies (paints, brushes), and collectible items like trading cards or display models.",
    ),
    "home": (
        "Home",
        "Identify items primarily used for household aesthetics and decoration. Look for framed artwork, mirrors, vases, candles, live indoor plants, ceramic plant pots, and seasonal/holiday decorations.",
    ),
    "kitchen": (
        "Kitchen",
        "Identify items associated with food storage, preparation, and consumption. Look for cookware, dishes, utensils, large appliances (fridges, washers), small appliances (toasters, blenders), and consumable food/beverage items.",
    ),
    "mobility": (
        "Mobility & Protective Gear",
        "Identify modes of transportation, their accessories, and associated protective gear. Look for cars, motorcycles, bicycles, scooters, crash helmets, vehicle spare parts (filters, wipers), and bike locks.",
    ),
    "paper": (
        "Books, Media & Paper",
        "Identify reading materials, physical media, and writing supplies. Look for bound books, magazines, paper documents, notebooks, pens, vinyl records, and optical discs (DVDs/CDs).",
    ),
    "pets": (
        "Pets",
        "Identify items specifically designed for the care, housing, or entertainment of animals. Look for dog leashes, pet food bowls, animal crates, soft pet beds, and pet-specific toys.",
    ),
    "sports": (
        "Sports & Outdoors",
        "Identify functional athletic gear, activewear, and outdoor recreation equipment. Look for gym shorts, athletic clothing, dumbbells, sports balls, tents, hiking poles, and protective outdoor covers. Exclude sport shoes (they go to Footwear).",
    ),
    "storage": (
        "Containers & Storage",
        "Identify utilitarian items designed solely to hold, organize, or package other items. Look for empty cardboard boxes, clear plastic bins, fabric dust bags, drawer organizers, and storage crates.",
    ),
    "textiles": (
        "Linens & Textiles",
        "Identify non-wearable fabric goods used throughout the home. Look for sheets, pillows, blankets, towels, floor rugs, and window curtains. Exclude wearable clothing.",
    ),
    "tools": (
        "Tools & Hardware",
        "Identify equipment used for DIY, repairs, maintenance, and yard work. Look for hand tools (hammers, wrenches), power tools (drills), hardware (screws, nails), garden shovels, fire extinguishers, and hand trucks.",
    ),
    "other": (
        "Other",
        "Use this category exclusively as a fallback. Assign this only if the visual characteristics and functional context of the item completely fail to match any of the other 19 defined categories.",
    ),
}

# Recognized text is clipped to the safety limits of the item API (Stage 3a), so a recognized item
# can always be saved.
MAX_NAME_LENGTH = 200
MAX_DESCRIPTION_LENGTH = 2_000
MAX_LONG_DESCRIPTION_LENGTH = 20_000
MAX_TAG_LENGTH = 100
MAX_TAGS = 50
# box_2d uses a normalized 0-1000 scale.
BOX_SCALE = 1000
