"""What the models are told a function is: the rule of the `functions` field of the recognition
prompts, and the prompt of the refresh, which reads an item's text. A change to either is its own
commit: the recognition prompt's gets a run of the recognition eval, as docs/architecture.md
describes under "Recognition eval"."""

# How many functions the prompts ask for at most. The item API allows MAX_FUNCTIONS_PER_ITEM, and
# the validation clips the list to it.
MAX_FUNCTIONS = 6

# What a function is, in the words of every prompt that asks for them
FUNCTION_FORM = (
    "each a short phrase in English of two to five words that starts with a verb in the third "
    'person, such as "boils water", "keeps drinks cold" or "carries a laptop"'
)


def functions_rule(noun: str) -> str:
    """The rule of the `functions` field of a recognition prompt, about an `item` or a
    `product`: one capability per function, as any thing of its kind has it."""
    return (
        f"- functions: An array of 0-{MAX_FUNCTIONS} functions of the {noun}, what it can do, "
        f"{FUNCTION_FORM}. One capability per function, the main ones first, as any {noun} of its "
        f"kind has it: not how often, where or by whom it is used, and nothing that the photo "
        f"does not show. An empty array when its functions cannot be told from the photo."
    )
