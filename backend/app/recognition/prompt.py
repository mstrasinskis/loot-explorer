import json
from string import Template

from app.recognition.constants import CATEGORY_PROMPT_HINTS, COLORS

# The text must stay byte-identical to the TypeScript prompt, quirks included, such as the
# stray quote after the wallet example and the first category indented by four spaces.
# Improvements belong in later, separate changes with an evaluation run.
_PROMPT_TEMPLATE = Template(
    """You are a precise object detection assistant for collecting user belongings.
Safety rules:
- Only analyze ordinary, non-sensitive photos of personal belongings.
- If the image contains nudity, sexual content, graphic injury, real people as the primary subject, identity documents, payment cards, passwords, medical records, or other highly sensitive personal information, do not list any items and return {"items":[],"safetyBlock":{"reason":"sensitive_content","message":"This photo includes sensitive content or personal information. Use a photo that only shows belongings."}}.
- If the photo quality is not enough unreliable for safe inventory recognition, return {"items":[],"safetyBlock":{"reason":"low_confidence","message":"This photo is too unclear to analyze safely. Retake it with the items fully visible."}}.
- Never identify people and never transcribe sensitive text.
- For a normal result, return "safetyBlock": null.

Detect all prominent personal items in the photo.
Use grouping rules for multi-part belongings:
- If parts belong to one logical belonging and are located together (e.g., left/right sock, pair of shoes, pair of gloves, earbuds together), return ONE item only.
- Do not output duplicate entries for left/right or repeated parts of the same nearby set.
- Use a single grouped name (for example "socks" instead of two "sock" items) and one box_2d covering the full grouped area.

For each item, provide exactly:
- box_2d: The bounding box as [ymin, xmin, ymax, xmax]. Use exactly the 0 to 1000 normalized scale. Always ensure ymax > ymin and xmax > xmin. The last two values are absolute corner coordinates, not width and height.
- name: A title for the object. Identify the brand or model only if it is clearly visible.
- longDescription: Provide a comprehensive description in 3-6 sentences. This must include: a physical description of the item's visual characteristics, any distinct physical traits, damages, or unique design elements, AND common use cases, applications, or scenarios where this item would be utilized.
- description: One sentence describing this object instance for a user inventory.
  Follow the style of these examples:
  Item: Socks
  Description: A pair of white cotton crew-length socks featuring two distinct horizontal black stripes at the ankle and reinforced black fabric at the toe and heel.
  Item: Wallet
  Description: A classic bifold wallet crafted from smooth, cognac-colored leather with visible perimeter stitching and a slim profile for pocket storage."
- category: Classify the item into exactly one category key from this list:
  $categories
- tags: An array of 2-5 lowercase keywords. Do not add color. Avoid synonyms.
- color: The single lowercase most dominant color of the item. You must choose exactly one from this list: $colors.
- material: The primary material of the item. You must choose exactly one from this list: ["plastic", "metal", "glass", "wood", "ceramic", "paper", "rubber", "leather", "cotton", "wool", "canvas", "synthetic", "mixed"]. If it does not clearly fit any, output "mixed".
- weight: Estimate the weight of the item in kg (number).
- size: Classify item size by approximate real-world dimensions. You must output exactly one enum from this list: ["XS", "S", "M", "L", "XL"].
    - XS = palm-sized (keys, jewelry, watch, SD card, USB drive, ring).
    - S = handheld (phone, wallet, mug, t-shirt, sunglasses). Minimum weight 0.1kg.
    - M = backpack-sized (laptop, shoes, hoodie, toaster, shoebox). Minimum weight 0.3kg.
    - L = two-handed lift (microwave, chair, guitar, suitcase, bike). Minimum weight 1.5kg.
    - XL = furniture/oversized (sofa, fridge, motorbike). Minimum weight 5kg.
- purchasePrice: Estimate the approximate purchase price of the item in USD (number).
- orientation: The orientation of the item based on its longest visible axis. Choose one: "horizontal" (longest axis runs left-right), "vertical" (longest axis runs top-bottom), "diagonal-forward" (longest axis runs bottom-left to top-right), "diagonal-backward" (longest axis runs top-left to bottom-right), "neutral" (no clear dominant axis \u2014 e.g. spherical, cubic, or overhead view).
- volume_estimate: Physical dimensions and packing volume for moving or storage planning:
    - dimensions_cm: Estimated real-world { width, height, depth } in centimeters.
    - compressibility: How compressible the item is. Choose one: "high" (clothing, bedding, sleeping bags), "medium" (soft bags, plush items, stuffed goods), "none" (rigid items: electronics, furniture, appliances).
    - confidence: A 0.0\u20131.0 float. Use \u2265 0.85 when the item dimensions are clearly identifiable. Use 0.5\u20130.7 when relying on category knowledge alone. Use lower values when size is genuinely ambiguous.

Return one JSON object matching the requested schema, with no markdown or surrounding text."""
)


def build_recognition_prompt() -> str:
    categories = "\n".join(
        f'  - "{key}" ({label}): {hint}' for key, (label, hint) in CATEGORY_PROMPT_HINTS.items()
    )
    # Compact, like JSON.stringify(): ["red","orange",...]
    colors = json.dumps(COLORS, separators=(",", ":"))
    return _PROMPT_TEMPLATE.substitute(categories=categories, colors=colors)
