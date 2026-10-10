import json
from string import Template

from app.catalog.fields import CATEGORY_LABELS, COLORS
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

Detect all prominent personal items in the photo.
Use grouping rules for multi-part belongings:
- If parts belong to one logical belonging and are located together (e.g., left/right sock, pair of shoes, pair of gloves, earbuds together), return ONE item only.
- Do not output duplicate entries for left/right or repeated parts of the same nearby set.
- Use a single grouped name (for example "socks" instead of two "sock" items) and one box_2d covering the full grouped area.

For each item, provide exactly:
- box_2d: The bounding box as [ymin, xmin, ymax, xmax]. Use exactly the 0 to 1000 normalized scale. Always ensure ymax > ymin and xmax > xmin. The last two values are absolute corner coordinates, not width and height.
- name: A title for the object. Identify the brand or model only if it is clearly visible.
- notes: An array of 3-6 notes for a user inventory, each one sentence of plain text. The first note says what the item is and what it is mostly made of, as a list entry would. The next notes each give one visible detail worth keeping: pattern, shape, parts, text, damage or a distinctive design feature. The last notes each name one purpose the item is likely used for, at least one, such as "Used for carrying groceries."
- category: Classify the item into exactly one category key from this list:
$categories
- colors: An array of 1-3 lowercase colors of the item, the most dominant first. You must choose them from this list: $colors. Add a second or third color only when it covers a large part of the item. Use "multicolor" alone for an item of many colors, such as a print.
- purchasePrice: Estimate the approximate purchase price of the item in USD (number).

Return one JSON object matching the requested schema, with no markdown or surrounding text."""
)


def build_recognition_prompt() -> str:
    categories = "\n".join(
        f'  - "{key}" ({CATEGORY_LABELS[key]}): {hint}' for key, hint in CATEGORY_HINTS.items()
    )
    # Compact, like JSON.stringify(): ["red","orange",...]
    colors = json.dumps(COLORS, separators=(",", ":"))
    return _PROMPT_TEMPLATE.substitute(categories=categories, colors=colors)
