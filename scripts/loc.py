#!/usr/bin/env python3
"""Count the lines of the repository's code by package and language.

Code, tests, generated files and JSON are counted apart. The files are the ones git tracks
or would track, so dependencies and build output stay out. It needs only Python 3 and git:

    python3 scripts/loc.py
"""

from __future__ import annotations

import io
import subprocess
import tokenize
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

LANGUAGES = {
    ".py": "Python",
    ".ts": "TypeScript",
    ".tsx": "TSX",
    ".css": "CSS",
    ".html": "HTML",
    ".sh": "Shell",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".ini": "INI",
    ".mako": "Mako",
    ".json": "JSON",
    ".webmanifest": "JSON",
}
FILE_LANGUAGES = {"Dockerfile": "Dockerfile"}
LOCK_FILES = {"package-lock.json", "skills-lock.json", "uv.lock"}

LINE_COMMENTS = {
    "TypeScript": ("//",),
    "TSX": ("//",),
    "JSON": ("//",),
    "Shell": ("#",),
    "YAML": ("#",),
    "TOML": ("#",),
    "INI": ("#", ";"),
    "Mako": ("#",),
    "Dockerfile": ("#",),
}
BLOCK_COMMENTS = {
    "TypeScript": ("/*", "*/"),
    "TSX": ("/*", "*/"),
    "JSON": ("/*", "*/"),
    "CSS": ("/*", "*/"),
    "HTML": ("<!--", "-->"),
}

# Each subdirectory of these is a package of its own, and a file directly in one belongs to
# the directory itself. Anywhere else, a file's package is its first two directories.
CONTAINERS = (
    "backend/app",
    "backend/evals",
    "frontend/src",
    "frontend/src/components",
    "frontend/src/features",
)
CATEGORIES = ("Code", "Tests", "Generated", "JSON")


@dataclass
class Count:
    files: int = 0
    blank: int = 0
    comment: int = 0
    code: int = 0

    def __iadd__(self, other: Count) -> Count:
        self.files += other.files
        self.blank += other.blank
        self.comment += other.comment
        self.code += other.code
        return self


def count_lines(text: str, language: str) -> Count:
    line_markers = LINE_COMMENTS.get(language, ())
    block = BLOCK_COMMENTS.get(language)
    count = Count(files=1)
    closing = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            count.blank += 1
        elif closing:
            count.comment += 1
            if closing in line:
                closing = None
        elif line.startswith(line_markers):
            count.comment += 1
        # lstrip("{") also takes JSX comments, {/* … */}.
        elif block and line.lstrip("{").startswith(block[0]):
            count.comment += 1
            opened = line.lstrip("{")[len(block[0]) :]
            if block[1] not in opened:
                closing = block[1]
        else:
            count.code += 1
    return count


def count_python(text: str) -> Count:
    """Count comments and docstrings as comments, with the tokenizer rather than by prefix."""
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, SyntaxError):
        return count_lines(text, "Python")

    layout = {tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER}
    statement_start = {None, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT}
    code_lines: set[int] = set()
    comment_lines: set[int] = set()
    previous = None
    for index, token in enumerate(tokens):
        lines = range(token.start[0], token.end[0] + 1)
        is_docstring = (
            token.type == tokenize.STRING
            and previous in statement_start
            and tokens[index + 1].type == tokenize.NEWLINE
        )
        if token.type == tokenize.COMMENT or is_docstring:
            comment_lines.update(lines)
        elif token.type not in layout:
            code_lines.update(lines)
        if token.type not in (tokenize.NL, tokenize.COMMENT):
            previous = token.type

    count = Count(files=1)
    for number, raw in enumerate(text.splitlines(), start=1):
        if number in code_lines:
            count.code += 1
        elif number in comment_lines:
            count.comment += 1
        elif not raw.strip():
            count.blank += 1
        else:
            count.code += 1
    return count


def language_of(path: PurePosixPath) -> str | None:
    if path.name in LOCK_FILES:
        return None
    return FILE_LANGUAGES.get(path.name) or LANGUAGES.get(path.suffix)


def category_of(path: PurePosixPath, language: str) -> str:
    if language == "JSON":
        return "JSON"
    if ".gen." in path.name:
        return "Generated"
    is_test_file = path.name.startswith("test_") or ".test." in path.name or ".spec." in path.name
    if "tests" in path.parts[:-1] or is_test_file:
        return "Tests"
    return "Code"


def package_of(path: PurePosixPath) -> str:
    folder = path.parent.as_posix()
    for container in sorted(CONTAINERS, key=len, reverse=True):
        if folder == container:
            return container
        if folder.startswith(container + "/"):
            return container + "/" + folder[len(container) + 1 :].split("/")[0]
    return "/".join(path.parent.parts[:2]) or "(root)"


def git_files() -> tuple[Path, list[str]]:
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout

    root = Path(git("rev-parse", "--show-toplevel").strip())
    listed = git("-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    return root, sorted({name for name in listed.split("\0") if name})


def print_table(title: str, key: str, groups: dict[str, dict[str, Count]], total: bool) -> None:
    rows: list[tuple[str, str, Count]] = []
    grand = Count()
    for group, by_language in groups.items():
        subtotal = Count()
        for position, language in enumerate(sorted(by_language)):
            rows.append((group if position == 0 else "", language, by_language[language]))
            subtotal += by_language[language]
        if len(by_language) > 1:
            rows.append(("", "all", subtotal))
        grand += subtotal
    if total:
        rows.append(("Total", "", grand))

    headers = (key, "Language", "Files", "Blank", "Comment", "Code")
    table = [headers] + [
        (group, language, str(c.files), str(c.blank), str(c.comment), str(c.code))
        for group, language, c in rows
    ]
    widths = [max(len(row[i]) for row in table) for i in range(len(headers))]

    def line(cells: tuple[str, ...]) -> str:
        left = [cell.ljust(width) for cell, width in zip(cells[:2], widths[:2], strict=True)]
        right = [cell.rjust(width) for cell, width in zip(cells[2:], widths[2:], strict=True)]
        return "  ".join(left + right).rstrip()

    rule = "  ".join("-" * width for width in widths)
    print(title)
    print(line(headers))
    print(rule)
    for index, cells in enumerate(table[1:], start=1):
        if total and index == len(table) - 1:
            print(rule)
        print(line(cells))
    print()


def main() -> None:
    root, names = git_files()
    by_category: dict[str, dict[str, dict[str, Count]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(Count))
    )
    summary: dict[str, dict[str, Count]] = defaultdict(lambda: defaultdict(Count))
    not_counted: Counter[str] = Counter()

    for name in names:
        path = PurePosixPath(name)
        file = root / name
        language = language_of(path)
        if language is None or not file.is_file():
            not_counted[path.name if path.name in LOCK_FILES else path.suffix or path.name] += 1
            continue
        text = file.read_text(encoding="utf-8", errors="replace")
        count = count_python(text) if language == "Python" else count_lines(text, language)
        category = category_of(path, language)
        by_category[category][package_of(path)][language] += count
        summary[category][language] += count

    for category in CATEGORIES:
        if category in by_category:
            packages = dict(sorted(by_category[category].items()))
            print_table(category, "Package", packages, total=True)
    ordered = {category: summary[category] for category in CATEGORIES if category in summary}
    print_table("Summary", "Category", ordered, total=False)
    print("Not counted:", ", ".join(f"{kind} {n}" for kind, n in not_counted.most_common()))


if __name__ == "__main__":
    main()
