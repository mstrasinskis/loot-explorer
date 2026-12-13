"""The item's vocabulary and the rules of its fields, which the item API, recognition, the
search and the assistant share. The frontend keeps the display labels, the icons and the swatches.
"""

from typing import Annotated, Literal, get_args

from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints
from pydantic_core import PydanticCustomError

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
    "multicolor",
]

CATEGORIES: tuple[Category, ...] = get_args(Category)
COLORS: tuple[Color, ...] = get_args(Color)
# Who wrote a note: the recognition at capture, the person in a form, or the agent of the
# decluttering sessions, which earlier versions had, from what the person said. Nothing writes
# `decluttering` any more, and the notes that have it keep it.
NoteSource = Literal["recognition", "user", "decluttering"]
NOTE_SOURCES: tuple[NoteSource, ...] = get_args(NoteSource)
# Who wrote a function: the recognition at capture, the person in a form, or the refresh of the
# functions, which reads the item's text.
FunctionSource = Literal["recognition", "user", "refresh"]
FUNCTION_SOURCES: tuple[FunctionSource, ...] = get_args(FunctionSource)
# What the person says of an item, with a button and without a model
# (docs/adr/0036-decluttering-in-the-chat.md): `loved`, never to be let go, which the search for
# replaceable things never offers as the one that could go, or `in_question`, a thing to rethink,
# which that search leaves out. An item without a mark has None.
Mark = Literal["loved", "in_question"]
MARKS: tuple[Mark, ...] = get_args(Mark)

# What stands in for a value outside its list where one is repaired rather than refused: the
# recognition output, and the rows of a data migration.
DEFAULT_CATEGORY: Category = "other"
DEFAULT_COLOR: Color = "multicolor"

# The label of each category, which the recognition prompt and the embedding text use. The
# embedding text in app/search/template.py holds it, so a label change also raises its
# TEMPLATE_VERSION.
CATEGORY_LABELS: dict[Category, str] = {
    "accessories": "Accessories",
    "bags": "Bags & Luggage",
    "cable": "Cables & Power",
    "care": "Health & Beauty",
    "cleaning": "Utility & Cleaning",
    "clothing": "Clothing",
    "electronics": "Electronics",
    "footwear": "Footwear",
    "furniture": "Furniture",
    "hobbies": "Hobbies, Toys & Collectibles",
    "home": "Home",
    "kitchen": "Kitchen",
    "mobility": "Mobility & Protective Gear",
    "paper": "Books, Media & Paper",
    "pets": "Pets",
    "sports": "Sports & Outdoors",
    "storage": "Containers & Storage",
    "textiles": "Linens & Textiles",
    "tools": "Tools & Hardware",
    "other": "Other",
}

# Recognition clips its text to these limits of the item API, so a recognized item can always be
# saved.
MAX_NAME_LENGTH = 200
# A note is one statement in free text, about an item or about the person.
MAX_NOTE_LENGTH = 500
MAX_NOTES_PER_ITEM = 30
MAX_NOTES_PER_PERSON = 100
# A function is one capability of an item as a short phrase, such as `boils water`. The prompts ask
# for fewer, MAX_FUNCTIONS in app/functions/prompt.py.
MAX_FUNCTION_LENGTH = 100
MAX_FUNCTIONS_PER_ITEM = 10
# The limit of the free-text fields that recognition does not fill.
MAX_SHORT_TEXT_LENGTH = 100
# How many identical things one item may stand for. The item's price, upkeep and use are those of
# one of them.
MAX_QUANTITY = 999
# The largest integer that a JavaScript number holds exactly.
MAX_SAFE_INTEGER = 2**53 - 1

# Days between uses, the options of the frontend's slider, with its labels. Zero means never.
USAGE_FREQUENCIES: dict[float, str] = {
    0: "Never",
    487: "Hardly ever",
    182.63: "Once or twice a year",
    91.31: "A few times a year",
    60.88: "Every few months",
    30.44: "Monthly",
    14: "Every couple of weeks",
    7: "Weekly",
    3.5: "A few times a week",
    2: "Almost every day",
    1: "Daily",
    0.25: "Many times a day",
}
DAYS_BETWEEN_USES_OPTIONS = tuple(USAGE_FREQUENCIES)

# An item ID as the API writes it, or empty
STORED_IN_PATTERN = r"^$|^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"


def _check_storable(value: object) -> object:
    """Reject NUL characters, which no stored text needs, and unpaired surrogates, which UTF-8,
    the encoding of SQLite's TEXT, cannot hold, although a JSON column could escape both. It runs
    before Pydantic's own string checks, so that each rule fails with a code of its own, and
    leaves anything but a string to those checks."""
    if isinstance(value, str):
        if "\x00" in value:
            raise PydanticCustomError("nul_character", "Text must not contain NUL characters")
        try:
            value.encode()
        except UnicodeEncodeError:
            raise PydanticCustomError(
                "unpaired_surrogate", "Text must not contain unpaired surrogates"
            ) from None
    return value


Storable = BeforeValidator(_check_storable)
StorableText = Annotated[str, Storable]
Name = Annotated[str, StringConstraints(max_length=MAX_NAME_LENGTH), Storable]
ShortText = Annotated[str, StringConstraints(max_length=MAX_SHORT_TEXT_LENGTH), Storable]


def _check_not_blank(value: str) -> str:
    if not value.strip():
        raise PydanticCustomError("blank_note", "A note needs text")
    return value


def _check_function_not_blank(value: str) -> str:
    if not value.strip():
        raise PydanticCustomError("blank_function", "A function needs text")
    return value


NotBlank = AfterValidator(_check_not_blank)
NoteText = Annotated[str, StringConstraints(max_length=MAX_NOTE_LENGTH), Storable, NotBlank]
FunctionText = Annotated[
    str,
    StringConstraints(max_length=MAX_FUNCTION_LENGTH),
    Storable,
    AfterValidator(_check_function_not_blank),
]

MAX_COLORS = 3


def _check_unique_colors(value: list[Color]) -> list[Color]:
    if len(set(value)) < len(value):
        raise PydanticCustomError("duplicate_color", "Each color may appear only once")
    return value


Colors = Annotated[
    list[Color],
    Field(min_length=1, max_length=MAX_COLORS, description="The dominant color first, each once"),
    AfterValidator(_check_unique_colors),
]


def _check_days_between_uses(value: float) -> float:
    if value not in DAYS_BETWEEN_USES_OPTIONS:
        options = ", ".join(str(option) for option in DAYS_BETWEEN_USES_OPTIONS)
        raise PydanticCustomError(
            "unknown_usage_frequency",
            "Must be one of the usage frequency options: {options}",
            {"options": options},
        )
    return value


DaysBetweenUses = Annotated[float, AfterValidator(_check_days_between_uses)]
