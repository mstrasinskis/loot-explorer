"""The messages between the app and the background blur's worker, over the worker's standard
input and output. Each message is a header of two lengths, then a JSON head and a body of bytes.

- A request's head holds `box`, the item's box within the photo or null, and its body is the
  photo, upright and without metadata, as the store keeps one.
- An answer's head holds `result`:
  - `blurred`, with the pixels' `mode`, `width` and `height`, and the pixels as its body
  - `nothing_found`, when the model found no item
  - `failed`, with the error's type in `error`, when the photo could not be blurred
"""

import json
import struct
from collections.abc import Mapping

# The lengths of the head and of the body
HEADER = struct.Struct(">II")


def message(head: Mapping[str, object], body: bytes = b"") -> bytes:
    """A message of `head` and `body`, as the other side reads it."""
    encoded = json.dumps(head).encode()
    return HEADER.pack(len(encoded), len(body)) + encoded + body
