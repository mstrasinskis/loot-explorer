"""The tests of scripts/release.py, with nothing but the standard library:
`python3 -m unittest discover -s scripts`.

Each test works on copies of the repository's files in a temporary folder, set to a version of
its own first, and never writes a file of the repository.
"""

from __future__ import annotations

import http.server
import io
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import release

REPOSITORY = Path(__file__).resolve().parent.parent
DAY = date(2026, 12, 1)
BASE = "0.4.2"

CHANGELOG = """# Changelog

What each release changes.

## [Unreleased]

### Upgrading

- **Set `SOURCE_URL` again.** See [the README](README.md#settings) and [ADR-0035](docs/adr/0035-releases-and-versions.md).

### Added

- The version in Settings.

## [0.4.2] - 2026-11-01

### Fixed

- A fix, in [the backend](backend/README.md), with [a link out](https://example.com/page) and [an anchor](#unreleased).

## [0.4.1] - 2026-10-01

### Added

- Something older.
"""


class Copy(unittest.TestCase):
    """A copy of the repository's files under `self.root`, at the version BASE, with the
    changelog above."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in release.FILES:
            if name != release.CHANGELOG:
                (self.root / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(REPOSITORY / name, self.root / name)
        self.write(release.CHANGELOG, CHANGELOG)
        texts = release.read_files(self.root)
        release.write_files(self.root, release.with_version(texts, BASE))

    def read(self, name: str) -> str:
        return (self.root / name).read_text(encoding="utf-8")

    def write(self, name: str, text: str) -> None:
        (self.root / name).write_text(text, encoding="utf-8")

    def snapshot(self) -> dict[str, bytes]:
        return {name: (self.root / name).read_bytes() for name in release.FILES}

    def run_main(self, *arguments: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = release.main(list(arguments), root=self.root, today=DAY)
        return status, out.getvalue(), err.getvalue()


class TheRepository(unittest.TestCase):
    def test_every_file_of_the_repository_names_one_version(self) -> None:
        version = release.current_version(release.read_files(REPOSITORY))
        release.parse_version(version)

    def test_the_formats_of_the_json_files_are_those_the_script_writes(self) -> None:
        for name in release.JSON_FORMATS:
            text = (REPOSITORY / name).read_text(encoding="utf-8")
            self.assertEqual(release.dump_json(name, json.loads(text)), text, name)


class Release(Copy):
    def test_writes_the_version_into_every_file(self) -> None:
        before = self.snapshot()

        status, out, err = self.run_main("0.5.0")

        self.assertEqual((status, err), (0, ""))
        texts = release.read_files(self.root)
        self.assertEqual(set(release.read_versions(texts).values()), {"0.5.0"})
        self.assertEqual(release.read_compose_tag(texts), "0.5")
        self.assertEqual(release.current_version(texts), "0.5.0")
        self.assertEqual(
            json.loads(texts[release.PACKAGE_LOCK])["packages"][""]["version"], "0.5.0"
        )
        self.assertIn('git commit -am "Release 0.5.0"', out)
        self.assertIn('git tag -a v0.5.0 -m "Release 0.5.0"', out)
        self.assertIn("git push origin main && git push origin v0.5.0", out)
        # Every file changed, and in each only the lines of the version.
        for name in release.FILES:
            old = before[name].decode().splitlines()
            new = texts[name].splitlines()
            changed = [pair for pair in zip(old, new, strict=False) if pair[0] != pair[1]]
            if name == release.CHANGELOG:
                self.assertEqual(len(new), len(old) + 2)
            else:
                self.assertEqual(len(new), len(old), name)
                expected = 2 if name == release.PACKAGE_LOCK else 1
                self.assertEqual(len(changed), expected, name)
                for _, line in changed:
                    self.assertTrue("0.5.0" in line or "0.5" in line, (name, line))

    def test_moves_the_unreleased_lines_under_the_version_with_the_day(self) -> None:
        self.run_main("0.5.0")

        changelog = self.read(release.CHANGELOG)
        self.assertIn(
            "## [Unreleased]\n\n## [0.5.0] - 2026-12-01\n\n### Upgrading\n\n- **Set `SOURCE_URL`",
            changelog,
        )
        self.assertIn("- The version in Settings.\n\n## [0.4.2] - 2026-11-01\n", changelog)
        self.assertEqual(changelog.replace("\n## [0.5.0] - 2026-12-01\n", "", 1), CHANGELOG)

    def test_a_release_after_it_needs_new_lines_under_unreleased(self) -> None:
        self.run_main("0.5.0")
        before = self.snapshot()

        status, _, err = self.run_main("0.5.1")

        self.assertEqual(status, 1)
        self.assertIn("nothing under ## [Unreleased]", err)
        self.assertEqual(self.snapshot(), before)

    def test_pins_the_minor_version_before_1_0_0_and_the_major_from_it(self) -> None:
        self.assertEqual(release.compose_pin("0.5.3"), "0.5")
        self.run_main("1.0.0")
        self.assertEqual(release.read_compose_tag(release.read_files(self.root)), "1")

    def test_runs_from_anywhere_in_the_repository(self) -> None:
        script = self.root / "scripts" / "release.py"
        script.parent.mkdir()
        shutil.copyfile(release.__file__, script)

        result = subprocess.run(
            [sys.executable, str(script), "--check"],
            cwd=self.root / "frontend",
            capture_output=True,
            text=True,
            check=False,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"Every file names {BASE}", result.stdout)


class Refusals(Copy):
    def assert_refused(self, arguments: list[str], reason: str) -> None:
        before = self.snapshot()
        status, out, err = self.run_main(*arguments)
        self.assertEqual(status, 1)
        self.assertEqual(out, "")
        self.assertIn(reason, err)
        self.assertEqual(self.snapshot(), before)

    def test_refuses_what_is_no_version(self) -> None:
        for text in ("0.5", "v0.5.0", "0.5.0-rc.1", "00.5.0", "0.05.0", "0.5.0.1", "x.y.z"):
            with self.subTest(text):
                self.assert_refused([text], "is no version")

    def test_refuses_a_version_that_is_not_after_the_current_one(self) -> None:
        for text in (BASE, "0.4.1", "0.3.9"):
            with self.subTest(text):
                self.assert_refused([text], f"is not after the current version, {BASE}")

    def test_refuses_files_that_name_different_versions(self) -> None:
        package = json.loads(self.read(release.PACKAGE))
        package["version"] = "0.4.3"
        self.write(release.PACKAGE, json.dumps(package, indent=2, ensure_ascii=False) + "\n")

        self.assert_refused(["0.5.0"], "more than one version")
        self.assert_refused(["--check"], "frontend/package.json: 0.4.3")

    def test_refuses_a_compose_tag_of_another_version(self) -> None:
        compose = self.read(release.COMPOSE).replace(":0.4\n", ":0.3\n")
        self.write(release.COMPOSE, compose)

        self.assert_refused(["0.5.0"], "pins the image's tag 0.3")
        self.assert_refused(["--check"], "pins the image's tag 0.3")

    def test_refuses_an_empty_unreleased(self) -> None:
        start = CHANGELOG.index("### Upgrading")
        self.write(
            release.CHANGELOG, CHANGELOG[:start] + CHANGELOG[CHANGELOG.index("## [0.4.2]") :]
        )

        self.assert_refused(["0.5.0"], "nothing under ## [Unreleased]")

    def test_refuses_a_version_that_has_an_entry_already(self) -> None:
        self.write(release.CHANGELOG, CHANGELOG.replace("## [0.4.1]", "## [0.5.0]"))

        self.assert_refused(["0.5.0"], "has an entry of 0.5.0 already")

    def test_refuses_a_json_file_that_it_would_reformat(self) -> None:
        package = json.loads(self.read(release.PACKAGE))
        self.write(release.PACKAGE, json.dumps(package, indent=4) + "\n")

        self.assert_refused(["0.5.0"], "is not formatted as the script writes it")


class Tags(Copy):
    def test_a_release_tag_prints_its_notes_and_the_outputs(self) -> None:
        outputs = self.root / "outputs"

        status, out, err = self.run_main(
            "--tag",
            f"v{BASE}",
            "--image",
            "ghcr.io/someone/loot-explorer",
            "--outputs",
            str(outputs),
            "--links",
            "https://example.com/loot/blob/v0.4.2",
        )

        self.assertEqual((status, err), (0, ""))
        self.assertEqual(
            out,
            "### Fixed\n\n- A fix, in [the backend](https://example.com/loot/blob/v0.4.2/backend/"
            "README.md), with [a link out](https://example.com/page) and [an anchor](#unreleased)"
            ".\n",
        )
        self.assertEqual(
            outputs.read_text(),
            "version=0.4.2\nrelease=0.4.2\nprerelease=false\n"
            "tags=ghcr.io/someone/loot-explorer:0.4.2,ghcr.io/someone/loot-explorer:0.4,"
            "ghcr.io/someone/loot-explorer:latest\n",
        )

    def test_a_candidate_is_a_prerelease_with_its_own_tag_alone(self) -> None:
        outputs = self.root / "outputs"

        status, out, _ = self.run_main(
            "--tag", "v0.4.2-rc.3", "--image", "registry/app", "--outputs", str(outputs)
        )

        self.assertEqual(status, 0)
        self.assertIn("- A fix, in [the backend](backend/README.md)", out)
        self.assertEqual(
            outputs.read_text(),
            "version=0.4.2\nrelease=0.4.2-rc.3\nprerelease=true\ntags=registry/app:0.4.2-rc.3\n",
        )

    def test_from_1_0_0_a_release_pushes_its_major_version_too(self) -> None:
        tag = release.parse_tag("v1.2.3")
        self.assertEqual(
            release.image_tags("app", tag), ["app:1.2.3", "app:1.2", "app:1", "app:latest"]
        )

    def test_refuses_a_tag_of_another_version(self) -> None:
        for tag in ("v0.4.1", "v0.5.0", "v0.5.0-rc.1"):
            with self.subTest(tag):
                status, out, err = self.run_main("--tag", tag)
                self.assertEqual((status, out), (1, ""))
                self.assertIn("where the files name 0.4.2", err)

    def test_refuses_what_is_no_release_tag(self) -> None:
        for tag in ("0.4.2", "v0.4", "v0.4.2-rc.0", "v0.4.2-rc.01", "v0.4.2-beta.1", "v0.4.2-rc"):
            with self.subTest(tag):
                status, _, err = self.run_main("--tag", tag)
                self.assertEqual(status, 1)
                self.assertIn("is no release tag", err)

    def test_refuses_a_tag_without_its_entry_in_the_changelog(self) -> None:
        self.write(release.CHANGELOG, CHANGELOG.replace("## [0.4.2] - 2026-11-01", "## [0.4.2]"))

        status, _, err = self.run_main("--tag", "v0.4.2")

        self.assertEqual(status, 1)
        self.assertIn("has no entry of 0.4.2", err)


class Health(http.server.BaseHTTPRequestHandler):
    body = b""

    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(self.body)

    def log_message(self, *arguments: object) -> None:
        pass


class TryImage(unittest.TestCase):
    def serve(self, health: dict) -> str:
        handler = type("Handler", (Health,), {"body": json.dumps(health).encode()})
        server = http.server.HTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}/api/health"

    def test_takes_the_answer_that_names_the_version(self) -> None:
        url = self.serve({"status": "ok", "version": "0.4.2", "sourceUrl": "https://example.com"})

        health = release.wait_for_health(url, "0.4.2", timeout=5, running=lambda: True)

        self.assertEqual(health["version"], "0.4.2")

    def test_refuses_an_answer_of_another_version(self) -> None:
        url = self.serve({"status": "ok", "version": "0.4.1"})

        with self.assertRaisesRegex(release.ReleaseError, "not version 0.4.2"):
            release.wait_for_health(url, "0.4.2", timeout=5, running=lambda: True)

    def test_gives_up_when_nothing_answers_or_the_container_stopped(self) -> None:
        server = http.server.HTTPServer(("127.0.0.1", 0), Health)
        url = f"http://127.0.0.1:{server.server_port}/api/health"
        server.server_close()

        with self.assertRaisesRegex(release.ReleaseError, "within 0.2 seconds"):
            release.wait_for_health(url, "0.4.2", timeout=0.2, running=lambda: True, interval=0.05)
        with self.assertRaisesRegex(release.ReleaseError, "stopped before"):
            release.wait_for_health(url, "0.4.2", timeout=5, running=lambda: False)

    def test_runs_the_image_with_made_up_settings_that_stay_off_the_command_line(self) -> None:
        environment = release.try_environment({"PATH": "/bin"})
        command = release.run_command("app:try", "step-try", 8879, "linux/arm64")

        self.assertRegex(environment["ENCRYPTION_KEY"], r"^[0-9a-f]{64}$")
        self.assertTrue(environment["OPENROUTER_API_KEY"].startswith("made-up-"))
        self.assertEqual(environment["OPENROUTER_BASE_URL"], "http://127.0.0.1:9/api/v1")
        self.assertEqual(environment["PATH"], "/bin")
        for value in environment.values():
            self.assertNotIn(value, command)
        self.assertEqual(command[-1], "app:try")
        self.assertIn("127.0.0.1:8879:8000", command)
        self.assertIn("linux/arm64", command)

    def test_checks_the_labels_of_the_image(self) -> None:
        labels = {
            "org.opencontainers.image.version": "0.4.2",
            "org.opencontainers.image.revision": "abc123",
            "org.opencontainers.image.source": "https://example.com/loot",
            "org.opencontainers.image.licenses": "AGPL-3.0-only",
        }
        release.check_labels(labels, "0.4.2")
        with self.assertRaisesRegex(release.ReleaseError, "label .*version is '0.4.2'"):
            release.check_labels(labels, "0.5.0")
        with self.assertRaisesRegex(release.ReleaseError, "no label .*revision"):
            release.check_labels({**labels, "org.opencontainers.image.revision": ""}, "0.4.2")
        with self.assertRaisesRegex(release.ReleaseError, "version is None"):
            release.check_labels(None, "0.4.2")


if __name__ == "__main__":
    unittest.main()
