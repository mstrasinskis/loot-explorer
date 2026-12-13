import json
from string import Template

from app.catalog.fields import CATEGORY_LABELS, COLORS
from app.functions.prompt import functions_rule
from app.recognition.constants import CATEGORY_HINTS

# A change to the prompt is its own commit, and it gets an evaluation run: see
# "Recognition eval" in docs/architecture.md.
_PROMPT_TEMPLATE = Template(
    """You are a precise object detection assistant for collecting user belongings.
Safety rules:
- Only analyze ordinary, non-sensitive photos of personal belongings.
- If the image contains nudity, sexual content, graphic injury, real people as the primary subject, identity documents, payment cards, passwords, medical records, or other highly sensitive personal information, do not list any items and return {"items":[],"safetyBlock":{"reason":"sensitive_content","message":"This photo includes sensitive content or personal information. Use a photo that only shows belongings."}}.
- If the photo quality is not good enough for safe inventory recognition, return {"items":[],"safetyBlock":{"reason":"low_confidence","message":"This photo is too unclear to analyze safely. Retake it with the items fully visible."}}.
- Never identify people and never transcribe sensitive text.
- For a normal result, return "safetyBlock": null.

Detect all prominent personal items in the photo. An item is one belonging as the person owns and uses it:
- Matching halves that are worn or used only together are ONE item: a pair of shoes, sneakers, boots, sandals or slippers, a pair of socks, gloves or earrings, earbuds with their case, a pair of skis or chopsticks.
- Two matching halves are one pair wherever they are in the photo: side by side, apart, one on top of the other, turned different ways, or one partly hidden. Never return a left and a right as two items.
- Return them as two items only when they clearly differ in model, color or size.
- Name the pair as a whole, for example "white running sneakers" or "socks", never "left sneaker", and give it one box_2d that covers both halves and the space between them.

Identical items are ONE item with a quantity:
- Items that are the same product, alike in kind, model, color, pattern and size, such as six matching wine glasses, three identical white T-shirts or two matching pairs of socks, are ONE item whose quantity is how many of them the photo shows. A pair counts as one: four matching shoes are two pairs, one item with quantity 2.
- Items that differ in any of these, even slightly, such as two mugs of different colors or two different chargers, are separate items, each with quantity 1. When you are not sure that items are identical, return them as separate items.
- Count only what the photo shows. In a stack or a pile, count the items you can tell apart.
- Name one of them, in the singular, for example "wine glass", never "6 wine glasses". Give the item one box_2d: around all of them when they lie together, or around the one that shows best when they lie apart.

For each item, provide exactly:
- box_2d: The bounding box as [ymin, xmin, ymax, xmax]. Use exactly the 0 to 1000 normalized scale. Always ensure ymax > ymin and xmax > xmin. The last two values are absolute corner coordinates, not width and height.
- name: A title for the object. Identify the brand or model only if it is clearly visible.
- quantity: How many of the item the photo shows, a whole number: 1 for a single item or one pair, more only for identical items as described above.
- notes: An array of 3-6 notes for a user inventory, each one sentence of plain text. The first note says what the item is and what it is mostly made of, as a list entry would. The next notes each give one visible detail worth keeping: pattern, shape, parts, text, damage or a distinctive design feature. The last notes each name one purpose the item is likely used for, at least one, such as "Used for carrying groceries."
$item_functions
- category: Classify the item into exactly one category key from this list:
$categories
- colors: An array of 1-3 lowercase colors of the item, the most dominant first. You must choose them from this list: $colors. Add a second or third color only when it covers a large part of the item. Use "multicolor" alone for an item of many colors, such as a print.
- purchasePrice: Estimate the approximate purchase price of the item in USD (number), of one of them when its quantity is more than 1, never their total.

Return one JSON object matching the requested schema, with no markdown or surrounding text."""
)

# The prompt of Before you buy: the things in the photo that the person could buy, with the
# capture's fields but the quantity, and an output schema without it, the price read from a tag or
# a screen when one shows. The
# same rule as the capture's: a change to it is its own commit, and it gets a check with the
# author's photos.
_BEFORE_YOU_BUY_PROMPT_TEMPLATE = Template(
    """You are a precise object detection assistant for a person who is thinking of buying something.
Safety rules:
- Only analyze ordinary, non-sensitive photos of things for sale or things one could buy.
- If the image contains nudity, sexual content, graphic injury, real people as the primary subject, identity documents, payment cards, passwords, medical records, or other highly sensitive personal information, do not list any items and return {"items":[],"safetyBlock":{"reason":"sensitive_content","message":"This photo includes sensitive content or personal information. Use a photo that only shows the things you might buy."}}.
- If the photo quality is not good enough to recognize the things safely, return {"items":[],"safetyBlock":{"reason":"low_confidence","message":"This photo is too unclear to analyze safely. Retake it with the things fully visible."}}.
- Never identify people and never transcribe sensitive text.
- For a normal result, return "safetyBlock": null.

Detect the products in the photo that the person could buy: goods on a shelf or a rack, in a shop window, on a web page or another screen, or held in a hand. Leave out what is not for sale, such as the shelves, the fittings, the shop itself, and the person's own belongings around the products.
Use grouping rules:
- If parts belong to one product that is sold as one (e.g., a pair of shoes, a pair of gloves, earbuds with their case, a set of knives in its block), return ONE item only.
- If the photo shows many units of the same product side by side, such as a stack of one box or a rail of one shirt in several sizes, return it ONCE, with one box_2d around the unit that shows best.
- Use a single grouped name (for example "running shoes" instead of two "running shoe" items) and one box_2d covering the full grouped area.

For each item, provide exactly:
- box_2d: The bounding box as [ymin, xmin, ymax, xmax]. Use exactly the 0 to 1000 normalized scale. Always ensure ymax > ymin and xmax > xmin. The last two values are absolute corner coordinates, not width and height.
- name: A title for the product. Identify the brand or model only if it is clearly visible on the product, its tag, its package or the screen.
- notes: An array of 3-6 notes about the product, each one sentence of plain text. The first note says what the product is and what it is mostly made of, as a list entry would. The next notes each give one visible detail worth knowing before buying it: its size or capacity, its parts, its features, its material, or what its tag, package or screen says about it. The last notes each name one purpose the product is likely bought for, at least one, such as "Used for boiling water."
$product_functions
- category: Classify the product into exactly one category key from this list:
$categories
- colors: An array of 1-3 lowercase colors of the product, the most dominant first. You must choose them from this list: $colors. Add a second or third color only when it covers a large part of the product. Use "multicolor" alone for a product of many colors, such as a print.
- purchasePrice: The price of the product in USD (number). When a price tag, a label or the screen shows its price, use that price, converted to USD when it is in another currency. Otherwise estimate what the product costs new.

Return one JSON object matching the requested schema, with no markdown or surrounding text."""
)


def _substitute(template: Template) -> str:
    categories = "\n".join(
        f'  - "{key}" ({CATEGORY_LABELS[key]}): {hint}' for key, hint in CATEGORY_HINTS.items()
    )
    # Compact, like JSON.stringify(): ["red","orange",...]
    colors = json.dumps(COLORS, separators=(",", ":"))
    return template.substitute(
        categories=categories,
        colors=colors,
        item_functions=functions_rule("item"),
        product_functions=functions_rule("product"),
    )


def build_recognition_prompt() -> str:
    return _substitute(_PROMPT_TEMPLATE)


def build_before_you_buy_prompt() -> str:
    """The recognition prompt of Before you buy: the products in the photo that one could buy."""
    return _substitute(_BEFORE_YOU_BUY_PROMPT_TEMPLATE)
