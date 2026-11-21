#!/usr/bin/env python3
"""Prepare a release of Loot Explorer, and check one (docs/adr/0035-releases-and-versions.md).

    python3 scripts/release.py X.Y.Z
        Write the version X.Y.Z into every file that holds it, the image's tag in compose.yaml
        among them, and move the changelog's Unreleased lines under X.Y.Z with today's date. It
        commits, tags and pushes nothing, and prints the steps that follow.

    python3 scripts/release.py --check
        Check that every file names one version, and compose.yaml its tag.

    python3 scripts/release.py --tag vX.Y.Z[-rc.N] [--image NAME] [--outputs FILE] [--links URL]
        Check a tag against the files and the changelog, and print the changelog's entry of the
        version, the notes of its GitHub release. With --image and --outputs, append the
        version, whether the tag is a candidate and the image's tags to FILE, for the release
        workflow. With --links, relative links in the notes start from URL.

    python3 scripts/release.py --try-image IMAGE --expect X.Y.Z [--platform P] [--name N]
                               [--port P] [--timeout S]
        Start a built image with made-up settings and a dead OpenRouter address, and check that
        its labels and /api/health name the version. It removes the container after.

A candidate, the tag vX.Y.Z-rc.N, goes on a release commit before vX.Y.Z: the files and the
changelog say X.Y.Z, and only the image's tag and the GitHub release say that it is a candidate.

It needs Python 3.11 or newer and nothing else, and runs from anywhere: the repository is the
folder above this script's.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import secrets
import subprocess
import sys
import time
import tomllib
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PYPROJECT = "backend/pyproject.toml"
UV_LOCK = "backend/uv.lock"
OPENAPI = "backend/openapi.json"
PACKAGE = "frontend/package.json"
PACKAGE_LOCK = "frontend/package-lock.json"
COMPOSE = "compose.yaml"
CHANGELOG = "CHANGELOG.md"
FILES = (PYPROJECT, UV_LOCK, OPENAPI, PACKAGE, PACKAGE_LOCK, COMPOSE, CHANGELOG)

VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
TAG = re.compile(rf"v(?P<version>{VERSION.pattern})(?:-rc\.(?P<candidate>[1-9][0-9]*))?")

# How each JSON file is written, which a rewrite must reproduce: npm's two files keep their
# characters as they are, and the backend's export writes its keys sorted, in ASCII.
JSON_FORMATS = {
    PACKAGE: {"indent": 2, "ensure_ascii": False},
    PACKAGE_LOCK: {"indent": 2, "ensure_ascii": False},
    OPENAPI: {"indent": 2, "sort_keys": True},
}

# The one line of compose.yaml that names the image, whose tag the release writes
COMPOSE_IMAGE = re.compile(r"^(?P<head>\s*image:\s*\S+?:)(?P<tag>[^\s:]+)[ \t]*$", re.MULTILINE)
UNRELEASED = "## [Unreleased]"
ENTRY = re.compile(r"^## \[(?P<version>[^\]]+)\](?: - (?P<day>\d{4}-\d{2}-\d{2}))?[ \t]*$")
LIST_LINE = re.compile(r"^\s*[-*] \S", re.MULTILINE)
# A link of Markdown whose target is relative: no scheme, no anchor alone, no absolute path
RELATIVE_LINK = re.compile(r"\]\((?![a-zA-Z][a-zA-Z0-9+.-]*:|#|/)(?P<target>[^)\s]+)\)")

# What --try-image starts the image with: no real key, and an OpenRouter that nothing answers,
# so that the start's ingestion fails at once and nothing leaves the machine
DEAD_OPENROUTER = "http://127.0.0.1:9/api/v1"
TRY_NAME = "loot-explorer-try"
TRY_PORT = 8000
TRY_TIMEOUT_SECONDS = 300


class ReleaseError(Exception):
    """Why the script refused, which it prints before it exits with 1."""


@dataclass(frozen=True)
class Tag:
    """A release's tag, vX.Y.Z, or a candidate's, vX.Y.Z-rc.N."""

    name: str
    version: str
    candidate: int | None

    @property
    def prerelease(self) -> bool:
        return self.candidate is not None


def parse_version(text: str) -> tuple[int, int, int]:
    if not VERSION.fullmatch(text):
        raise ReleaseError(f"{text!r} is no version: it must be MAJOR.MINOR.PATCH, such as 0.2.0")
    major, minor, patch = (int(part) for part in text.split("."))
    return major, minor, patch


def parse_tag(text: str) -> Tag:
    match = TAG.fullmatch(text)
    if match is None:
        raise ReleaseError(
            f"{text!r} is no release tag: it must be vMAJOR.MINOR.PATCH, such as v0.2.0, or a "
            "candidate's, such as v0.2.0-rc.1"
        )
    candidate = match["candidate"]
    return Tag(text, match["version"], None if candidate is None else int(candidate))


def compose_pin(version: str) -> str:
    """The tag that compose.yaml pins: the minor version before 1.0.0, then the major."""
    major, minor, _ = parse_version(version)
    return f"{major}.{minor}" if major == 0 else str(major)


def image_tags(image: str, tag: Tag) -> list[str]:
    """The tags that a release pushes: a candidate only its own, and a release its version,
    its minor version, from 1.0.0 its major version, and latest."""
    if tag.prerelease:
        return [f"{image}:{tag.name.removeprefix('v')}"]
    major, minor, _ = parse_version(tag.version)
    names = [tag.version, f"{major}.{minor}"]
    if major > 0:
        names.append(str(major))
    names.append("latest")
    return [f"{image}:{name}" for name in names]


# The files


def read_files(root: Path) -> dict[str, str]:
    texts = {}
    for name in FILES:
        path = root / name
        try:
            texts[name] = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            raise ReleaseError(f"{name} is missing from {root}") from None
    return texts


def write_files(root: Path, texts: dict[str, str]) -> None:
    for name, text in texts.items():
        # newline="" keeps the line endings that the text holds.
        with (root / name).open("w", encoding="utf-8", newline="") as file:
            file.write(text)


def _json(name: str, text: str) -> dict:
    data = json.loads(text)
    if dump_json(name, data) != text:
        raise ReleaseError(
            f"{name} is not formatted as the script writes it, so a rewrite would change more "
            "than its version"
        )
    return data


def dump_json(name: str, data: dict) -> str:
    return json.dumps(data, **JSON_FORMATS[name]) + "\n"


def _project_block(text: str) -> re.Match[str]:
    """The [project] table of pyproject.toml, up to the next table."""
    match = re.search(
        r"^\[project\][ \t]*\n(?P<body>.*?)(?=^\[|\Z)", text, re.MULTILINE | re.DOTALL
    )
    if match is None:
        raise ReleaseError(f"{PYPROJECT} has no [project] table")
    return match


def _lock_entry(name: str) -> re.Pattern[str]:
    """The project's own entry in uv.lock: its name, then its version."""
    return re.compile(
        rf'^(?P<head>\[\[package\]\]\nname = "{re.escape(name)}"\nversion = ")(?P<version>[^"]*)"',
        re.MULTILINE,
    )


def read_versions(texts: dict[str, str]) -> dict[str, str]:
    """The version that each place names, by the place, with compose.yaml's tag apart."""
    pyproject = tomllib.loads(texts[PYPROJECT])["project"]
    versions = {PYPROJECT: pyproject["version"]}

    entries = _lock_entry(pyproject["name"]).findall(texts[UV_LOCK])
    if len(entries) != 1:
        raise ReleaseError(f"{UV_LOCK} has no single entry of {pyproject['name']}")
    versions[UV_LOCK] = entries[0][1]

    versions[OPENAPI] = _json(OPENAPI, texts[OPENAPI])["info"]["version"]
    versions[PACKAGE] = _json(PACKAGE, texts[PACKAGE])["version"]
    lock = _json(PACKAGE_LOCK, texts[PACKAGE_LOCK])
    versions[PACKAGE_LOCK] = lock["version"]
    versions[f'{PACKAGE_LOCK} (packages."")'] = lock["packages"][""]["version"]
    return versions


def read_compose_tag(texts: dict[str, str]) -> str:
    matches = list(COMPOSE_IMAGE.finditer(texts[COMPOSE]))
    if len(matches) != 1:
        raise ReleaseError(f"{COMPOSE} has no single image line with a tag")
    return matches[0]["tag"]


def current_version(texts: dict[str, str]) -> str:
    """The one version that every file names, or the refusal that lists what each names."""
    versions = read_versions(texts)
    named = set(versions.values())
    if len(named) != 1:
        lines = "\n".join(f"  {place}: {version}" for place, version in versions.items())
        raise ReleaseError(f"The files name more than one version:\n{lines}")
    version = named.pop()
    parse_version(version)
    tag = read_compose_tag(texts)
    if tag != compose_pin(version):
        raise ReleaseError(
            f"{COMPOSE} pins the image's tag {tag}, where version {version} pins "
            f"{compose_pin(version)}"
        )
    return version


def with_version(texts: dict[str, str], version: str) -> dict[str, str]:
    """The files that hold the version, each with `version` in place of the one it names."""
    new = {}

    block = _project_block(texts[PYPROJECT])
    body, count = re.subn(
        r'^version = "[^"]*"', f'version = "{version}"', block["body"], count=1, flags=re.MULTILINE
    )
    if count != 1:
        raise ReleaseError(f"{PYPROJECT} has no version line in its [project] table")
    pyproject = texts[PYPROJECT]
    new[PYPROJECT] = pyproject[: block.start("body")] + body + pyproject[block.end("body") :]

    name = tomllib.loads(texts[PYPROJECT])["project"]["name"]
    new[UV_LOCK], count = _lock_entry(name).subn(rf'\g<head>{version}"', texts[UV_LOCK])
    if count != 1:
        raise ReleaseError(f"{UV_LOCK} has no single entry of {name}")

    openapi = _json(OPENAPI, texts[OPENAPI])
    openapi["info"]["version"] = version
    new[OPENAPI] = dump_json(OPENAPI, openapi)

    package = _json(PACKAGE, texts[PACKAGE])
    package["version"] = version
    new[PACKAGE] = dump_json(PACKAGE, package)

    lock = _json(PACKAGE_LOCK, texts[PACKAGE_LOCK])
    lock["version"] = version
    lock["packages"][""]["version"] = version
    new[PACKAGE_LOCK] = dump_json(PACKAGE_LOCK, lock)

    read_compose_tag(texts)
    new[COMPOSE] = COMPOSE_IMAGE.sub(rf"\g<head>{compose_pin(version)}", texts[COMPOSE])
    return new


# The changelog


def _sections(changelog: str) -> list[tuple[str, int, int]]:
    """Each section of the changelog that a `## ` heading opens: its heading, and where its body
    starts and ends."""
    headings = list(re.finditer(r"^## .*$", changelog, re.MULTILINE))
    ends = [heading.start() for heading in headings[1:]] + [len(changelog)]
    return [
        (heading.group().rstrip(), heading.end() + 1, end)
        for heading, end in zip(headings, ends, strict=True)
    ]


def release_entry(changelog: str, version: str) -> str | None:
    """The body of the changelog's entry of `version`, or None when it has none."""
    for heading, start, end in _sections(changelog):
        match = ENTRY.match(heading)
        if match and match["version"] == version and match["day"]:
            return changelog[start:end]
    return None


def with_release(changelog: str, version: str, day: date) -> str:
    """The changelog with its Unreleased lines under `version` and `day`, and an empty
    Unreleased above them."""
    unreleased = [section for section in _sections(changelog) if section[0] == UNRELEASED]
    if len(unreleased) != 1:
        raise ReleaseError(f"{CHANGELOG} has no single {UNRELEASED} heading")
    if any(
        (match := ENTRY.match(heading)) and match["version"] == version
        for heading, _, _ in _sections(changelog)
    ):
        raise ReleaseError(f"{CHANGELOG} has an entry of {version} already")
    _, start, end = unreleased[0]
    if not LIST_LINE.search(changelog[start:end]):
        raise ReleaseError(
            f"{CHANGELOG} has nothing under {UNRELEASED}: a release says what it changes"
        )
    heading = f"## [{version}] - {day.isoformat()}"
    return changelog[:start] + f"\n{heading}\n" + changelog[start:]


def release_notes(changelog: str, version: str, links: str | None = None) -> str:
    """The entry of `version`, as the GitHub release's notes, with its relative links starting
    from `links` when it is given."""
    body = release_entry(changelog, version)
    if body is None or not LIST_LINE.search(body):
        raise ReleaseError(f"{CHANGELOG} has no entry of {version} with a date and its lines")
    notes = body.strip() + "\n"
    if links:
        base = links if links.endswith("/") else f"{links}/"
        notes = RELATIVE_LINK.sub(lambda match: f"]({base}{match['target']})", notes)
    return notes


# The modes


def prepare_release(root: Path, version: str, day: date) -> list[str]:
    """Write `version` into every file and the changelog's entry, after every check passed, and
    return the files written. A refusal writes nothing."""
    new = parse_version(version)
    texts = read_files(root)
    current = current_version(texts)
    if new <= parse_version(current):
        raise ReleaseError(f"{version} is not after the current version, {current}")
    changed = with_version(texts, version)
    changed[CHANGELOG] = with_release(texts[CHANGELOG], version, day)
    write_files(root, changed)
    return [name for name in FILES if changed[name] != texts[name]]


def check_tag(root: Path, name: str, links: str | None = None) -> tuple[Tag, str]:
    """The tag with the notes of its release, or the refusal of a tag that names another version
    than the files, or one without its entry in the changelog."""
    tag = parse_tag(name)
    texts = read_files(root)
    version = current_version(texts)
    if tag.version != version:
        raise ReleaseError(f"The tag {name} names {tag.version}, where the files name {version}")
    return tag, release_notes(texts[CHANGELOG], version, links)


def workflow_outputs(tag: Tag, image: str | None) -> str:
    """The lines of $GITHUB_OUTPUT that the release workflow reads."""
    lines = [
        f"version={tag.version}",
        f"release={tag.name.removeprefix('v')}",
        f"prerelease={'true' if tag.prerelease else 'false'}",
    ]
    if image:
        lines.append(f"tags={','.join(image_tags(image, tag))}")
    return "".join(f"{line}\n" for line in lines)


def next_steps(version: str, written: list[str], day: date) -> str:
    return "\n".join(
        [
            f"Wrote {version} into "
            f"{', '.join(name for name in written if name not in (CHANGELOG, COMPOSE))}, "
            f"the image's tag {compose_pin(version)} into {COMPOSE}, and moved the lines under "
            f"{UNRELEASED} in {CHANGELOG} to [{version}] - {day.isoformat()}.",
            "",
            "Next:",
            "  1. Read the change: git diff",
            f'  2. Commit it: git commit -am "Release {version}"',
            f'  3. Tag the commit: git tag -a v{version} -m "Release {version}"',
            f"  4. Push the commit, then the tag: git push origin main && git push origin v{version}",
            "",
            f"The tag starts the release workflow. A candidate first is the tag v{version}-rc.1 on "
            "the same commit, pushed before the release's.",
        ]
    )


# The try of a built image


def try_environment(base: dict[str, str]) -> dict[str, str]:
    """The environment of `docker run`, with the image's required settings made up for one try:
    an instance key that seals nothing, a key that OpenRouter would refuse, and an OpenRouter
    address that nothing answers."""
    return {
        **base,
        "ENCRYPTION_KEY": secrets.token_hex(32),
        "OPENROUTER_API_KEY": f"made-up-{secrets.token_hex(16)}",
        "OPENROUTER_BASE_URL": DEAD_OPENROUTER,
    }


def run_command(image: str, name: str, port: int, platform: str | None) -> list[str]:
    """`docker run` of a try, which hands the settings over by their names alone, so that no
    value is on the command line."""
    command = ["docker", "run", "--detach", "--name", name, "--publish", f"127.0.0.1:{port}:8000"]
    if platform:
        command += ["--platform", platform]
    for setting in ("ENCRYPTION_KEY", "OPENROUTER_API_KEY", "OPENROUTER_BASE_URL"):
        command += ["--env", setting]
    return [*command, image]


def check_labels(labels: dict[str, str] | None, version: str) -> None:
    expected = {
        "org.opencontainers.image.version": version,
        "org.opencontainers.image.licenses": "AGPL-3.0-only",
    }
    for label, value in expected.items():
        found = (labels or {}).get(label)
        if found != value:
            raise ReleaseError(f"The image's label {label} is {found!r}, not {value!r}")
    for label in ("org.opencontainers.image.revision", "org.opencontainers.image.source"):
        if not (labels or {}).get(label):
            raise ReleaseError(f"The image has no label {label}")


def wait_for_health(
    url: str,
    version: str,
    timeout: float,
    running: Callable[[], bool],
    interval: float = 2,
) -> dict:
    """The health check's answer once the server gives one, which must name `version`, or the
    refusal of a server that stopped or never answered within `timeout` seconds."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            with urllib.request.urlopen(url, timeout=5) as response:
                health = json.load(response)
        # A refused or reset connection, a timeout, an error status or a body that is no JSON
        except (OSError, http.client.HTTPException, ValueError):
            if not running():
                raise ReleaseError("The container stopped before its server answered") from None
            if time.monotonic() >= deadline:
                raise ReleaseError(
                    f"Nothing answered at {url} within {timeout:g} seconds"
                ) from None
            time.sleep(interval)
            continue
        if health.get("status") != "ok" or health.get("version") != version:
            raise ReleaseError(f"{url} answered {health}, not version {version}")
        return health


def _docker(*arguments: str, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        ["docker", *arguments], capture_output=True, text=True, env=env, check=False
    )
    if result.returncode != 0:
        raise ReleaseError(f"docker {arguments[0]} failed: {result.stderr.strip()}")
    return result.stdout


def try_image(
    image: str, version: str, name: str, port: int, platform: str | None, timeout: float
) -> dict:
    """Start `image` once and read its version, then remove the container, and print its log
    when the try failed."""
    labels = json.loads(_docker("image", "inspect", "--format", "{{json .Config.Labels}}", image))
    check_labels(labels, version)
    if _docker("ps", "--all", "--quiet", "--filter", f"name=^/{name}$").strip():
        raise ReleaseError(f"A container named {name} exists already")
    try:
        _docker(
            *run_command(image, name, port, platform)[1:], env=try_environment(dict(os.environ))
        )
        return wait_for_health(
            f"http://127.0.0.1:{port}/api/health",
            version,
            timeout,
            lambda: _docker("inspect", "--format", "{{.State.Running}}", name).strip() == "true",
        )
    except ReleaseError:
        log = subprocess.run(["docker", "logs", name], capture_output=True, text=True, check=False)
        print(log.stdout + log.stderr, file=sys.stderr)
        raise
    finally:
        subprocess.run(["docker", "rm", "--force", name], capture_output=True, check=False)


# The command


def parse_arguments(arguments: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="release.py",
        description="Prepare a release of Loot Explorer, and check one.",
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("version", nargs="?", help="the new version, MAJOR.MINOR.PATCH")
    mode.add_argument("--check", action="store_true", help="check that the files name one version")
    mode.add_argument("--tag", help="check a tag, vX.Y.Z or vX.Y.Z-rc.N, and print its notes")
    mode.add_argument("--try-image", metavar="IMAGE", help="start a built image and check it")
    parser.add_argument("--image", help="with --tag: the image's name, for the tags to push")
    parser.add_argument("--outputs", type=Path, help="with --tag: the file to append outputs to")
    parser.add_argument("--links", help="with --tag: where relative links in the notes start")
    parser.add_argument("--expect", help="with --try-image: the version it must name")
    parser.add_argument("--platform", help="with --try-image: the platform to run")
    parser.add_argument("--name", default=TRY_NAME, help="with --try-image: the container's name")
    parser.add_argument("--port", type=int, default=TRY_PORT, help="with --try-image: the port")
    parser.add_argument(
        "--timeout",
        type=float,
        default=TRY_TIMEOUT_SECONDS,
        help="with --try-image: the seconds to wait for the server",
    )
    options = parser.parse_args(arguments)
    if options.try_image and not options.expect:
        parser.error("--try-image needs --expect")
    return options


def main(arguments: list[str] | None = None, root: Path = ROOT, today: date | None = None) -> int:
    options = parse_arguments(sys.argv[1:] if arguments is None else arguments)
    try:
        if options.check:
            version = current_version(read_files(root))
            print(
                f"Every file names {version}, and {COMPOSE} the image's tag {compose_pin(version)}."
            )
        elif options.tag:
            tag, notes = check_tag(root, options.tag, options.links)
            if options.outputs:
                with options.outputs.open("a", encoding="utf-8") as file:
                    file.write(workflow_outputs(tag, options.image))
            sys.stdout.write(notes)
        elif options.try_image:
            parse_version(options.expect)
            try_image(
                options.try_image,
                options.expect,
                options.name,
                options.port,
                options.platform,
                options.timeout,
            )
            print(f"{options.try_image} started and answered version {options.expect}.")
        else:
            day = today or date.today()
            written = prepare_release(root, options.version, day)
            print(next_steps(options.version, written, day))
    except ReleaseError as error:
        print(f"release.py: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
