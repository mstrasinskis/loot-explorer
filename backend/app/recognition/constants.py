"""What the recognition prompt and the output schema need beyond the item's vocabulary in
app/catalog/fields.py: the category hints, the safety reasons, the box scale and how many notes
the prompt asks for."""

from typing import Literal, get_args

from app.catalog.fields import Category

SafetyReason = Literal["sensitive_content", "low_confidence", "unsupported_content"]
SAFETY_REASONS: tuple[SafetyReason, ...] = get_args(SafetyReason)

# The hint that the prompt gives for each category, under its label from CATEGORY_LABELS. They
# can change without touching the frontend's display labels.
CATEGORY_HINTS: dict[Category, str] = {
    "accessories": "Identify wearable accessories that are not primary clothing garments or shoes. Look for items like jewelry, watches, eyewear, hats, belts, wallets, umbrellas, and cold-weather accessories (scarves/gloves).",
    "bags": "Identify items designed for carrying personal belongings. Look for visual cues like straps, handles, zippers, and compartments. Includes luggage, backpacks, purses, and protective carrying cases.",
    "cable": "Identify electrical power and connectivity accessories. Look for wires, plugs, USB ports, power strips, batteries, and portable power banks. Exclude the actual electronic devices they connect to.",
    "care": "Identify personal hygiene, medical, and cosmetic items. Look for medicine bottles, makeup palettes, tubes, perfume bottles, grooming clippers, and first-aid supplies. Differentiate from cleaning chemicals by looking for body/skin-safe context.",
    "cleaning": "Identify items used for household cleaning and laundry tasks. Look for vacuums, mops, chemical spray bottles, irons, laundry baskets, and detergent boxes/jugs. Differentiate sprays from personal care by looking for household/industrial branding.",
    "clothing": "Identify everyday wearable fabric garments like shirts, pants, dresses, jackets, and coats. Exclude any footwear and explicitly exclude athletic/gym wear (e.g., spandex, running shorts, team jerseys).",
    "electronics": "Identify personal consumer electronics and tech gadgets. Look for screens, lenses, buttons, and electronic interfaces. Includes phones, computers, audio equipment, and cameras. Exclude large household appliances.",
    "footwear": "Identify all types of footwear meant to be worn on the feet. Includes sneakers, athletic shoes, boots, heels, sandals, and formal shoes. Look for soles, laces, and distinct shoe silhouettes.",
    "furniture": "Identify large, standalone household items used to support human activity or hold objects. Look for structural pieces like beds, sofas, chairs, tables, desks, and shelving units.",
    "hobbies": "Identify items used for leisure, creativity, play, or collecting. Look for children's toys, board games, musical instruments (guitars, keyboards), art supplies (paints, brushes), and collectible items like trading cards or display models.",
    "home": "Identify items primarily used for household aesthetics and decoration. Look for framed artwork, mirrors, vases, candles, live indoor plants, ceramic plant pots, and seasonal/holiday decorations.",
    "kitchen": "Identify items associated with food storage, preparation, and consumption. Look for cookware, dishes, utensils, large appliances (fridges, washers), small appliances (toasters, blenders), and consumable food/beverage items.",
    "mobility": "Identify modes of transportation, their accessories, and associated protective gear. Look for cars, motorcycles, bicycles, scooters, crash helmets, vehicle spare parts (filters, wipers), and bike locks.",
    "paper": "Identify reading materials, physical media, and writing supplies. Look for bound books, magazines, paper documents, notebooks, pens, vinyl records, and optical discs (DVDs/CDs).",
    "pets": "Identify items specifically designed for the care, housing, or entertainment of animals. Look for dog leashes, pet food bowls, animal crates, soft pet beds, and pet-specific toys.",
    "sports": "Identify functional athletic gear, activewear, and outdoor recreation equipment. Look for gym shorts, athletic clothing, dumbbells, sports balls, tents, hiking poles, and protective outdoor covers. Exclude sport shoes (they go to Footwear).",
    "storage": "Identify utilitarian items designed solely to hold, organize, or package other items. Look for empty cardboard boxes, clear plastic bins, fabric dust bags, drawer organizers, and storage crates.",
    "textiles": "Identify non-wearable fabric goods used throughout the home. Look for sheets, pillows, blankets, towels, floor rugs, and window curtains. Exclude wearable clothing.",
    "tools": "Identify equipment used for DIY, repairs, maintenance, and yard work. Look for hand tools (hammers, wrenches), power tools (drills), hardware (screws, nails), garden shovels, fire extinguishers, and hand trucks.",
    "other": "Use this category exclusively as a fallback. Assign this only if the visual characteristics and functional context of the item completely fail to match any of the other 19 defined categories.",
}

# box_2d uses a normalized 0-1000 scale.
BOX_SCALE = 1000

# How many notes the prompt asks for per item. The item API allows more, and the validation clips
# the list to its limit. The recognition eval flags an item with fewer than MIN_NOTES.
MIN_NOTES = 3
MAX_NOTES = 6
