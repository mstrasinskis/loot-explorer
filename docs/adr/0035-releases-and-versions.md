# ADR-0035: A release is a semantic version, a changelog entry and a tag that publishes the image

**Status:** Accepted · 2026-11-20 · Updated 2026-12-10

This ADR is built ([architecture.md](../architecture.md#releases)): both packages say the version, [CHANGELOG.md](../../CHANGELOG.md) has an entry for each release, and its tag names it, `v0.1.0` and `v0.2.0`; `/api/health` and Settings show the version with the link to the source, the image's labels say what it is, `scripts/release.py` prepares and checks a release, `.github/workflows/` holds the two workflows, and [SECURITY.md](../../SECURITY.md) says which releases get fixes. The Checks workflow runs on every push and passes on `main`. The Release workflow published the first image, `0.2.0`, after its candidate `0.2.0-rc.1`, with a signed provenance that `gh attestation verify` accepts, and [install.md](../install.md) and [running.md](../running.md#upgrading) are the guides to installing and upgrading it. It builds on [ADR-0033](0033-one-image-with-sqlite.md), whose image a release publishes, says what that ADR's upgrades promise, and is the ADR that the build's two external services need, GitHub Actions and GitHub's container registry.

## Context

- **What says a version today.** Both packages say 0.1.0, a number that nothing ever raised, and no screen or response shows it. No tag names a release and no file lists what changed: the cloud runs whatever `main` held when the author last deployed it.
- **What people expect of an image they run.** They pin it by its version, read what a release changes before they take it, upgrade by pulling a newer tag over their data, and say which version they run when something breaks.
- **What a version of this app can promise.** The API serves the app's own frontend, which ships in the same image ([ADR-0033](0033-one-image-with-sqlite.md)), so nobody else builds on it. What other people depend on is the data directory, the settings, and the commands that run in the container.
- **The license asks for the source.** The code is under AGPL-3.0, whose section 13 has whoever lets people use a changed version over a network offer them its source. An instance that names its version and links to the source does that for an unchanged image.
- **Nothing runs the checks but the author.** The tests, the linters and the secret scan of [AGENTS.md](../../AGENTS.md#secrets) run on the author's machine before a commit, and no workflow runs any of them.
- **The alternatives weighed:**
  - **Calendar versions,** such as 2026.11: they say when a release came out, not whether an upgrade needs a step by hand.
  - **A version for each package:** the two ship in one image and never apart.
  - **A release tool,** release-please or semantic-release, which takes the version and the notes from the commit messages: it needs Conventional Commits, which this history does not follow, and it writes for developers, where the changelog is for the people who run the app.
  - **Docker Hub beside GitHub's registry:** a second account and a secret in the workflow, for an image that people find by the README either way.
  - **Signatures and a bill of materials for the image:** left until somebody asks for them. The image's labels name the commit it was built from, and `docker build .` at that commit builds it again.

## Decision

- **A version is `MAJOR.MINOR.PATCH`,** read as [Semantic Versioning](https://semver.org/spec/v2.0.0.html) reads it, over the data directory, the settings and the container's commands:
  - **A patch release** only fixes. No setting changes, and the data directory opens as before.
  - **A minor release** adds. A new setting has a default, and the migrations at the start carry the data directory over.
  - **A major release** needs a step by hand from whoever runs the instance: a setting that left or changed its meaning, or a data directory that only an export and an import carry over.
  - **Before 1.0.0, a minor release may need such a step too.** The changelog names it under *Upgrading*, and a patch release never needs one. 1.0.0 is the author's call: the release from which only a major one asks for a step by hand.
- **One version names the whole app.** `backend/pyproject.toml` and `frontend/package.json` hold it, with their lock files, and the API's `info.version` in `backend/openapi.json` follows the backend's. The server reads it from its `pyproject.toml`, which the image holds beside the code.
- **`CHANGELOG.md` at the root says what each release changes,** for the people who run the app and use it, in the format of [Keep a Changelog](https://keepachangelog.com/en/1.1.0/): *Added*, *Changed*, *Fixed*, *Removed* and *Security*, and before them *Upgrading*, in a release that needs a step by hand. A change that such a person would notice adds its line under *Unreleased* in the same commit.
- **A release is three steps of the author's:**
  1. `python3 scripts/release.py X.Y.Z` writes the version into the files that hold it, the image's tag in `compose.yaml` among them, and moves the changelog's *Unreleased* lines under the version with the day's date.
  2. The author reads the result and commits it as `Release X.Y.Z`.
  3. The author puts the annotated tag `vX.Y.Z` on that commit and pushes it. Nothing pushes a tag automatically.
- **The tag starts the release workflow,** which:
  - refuses a tag that is not on `main`, that differs from the version in either package, or that has no entry in the changelog
  - runs the checks below
  - builds the image for amd64 and arm64, starts it and reads the version from `/api/health`
  - pushes it to `ghcr.io/mstrasinskis/loot-explorer` as `X.Y.Z`, `X.Y` and `latest`, and from 1.0.0 as `X` too, with BuildKit's provenance of its build and the list of its packages, an SBOM, beside it in the registry
  - signs its provenance through GitHub's attestations, which `gh attestation verify` checks, while the repository is public: a private one has them only on GitHub Enterprise Cloud
  - opens a GitHub release with the changelog's entry as its notes
- **A tag `vX.Y.Z-rc.N` publishes a candidate:** the image under that one tag, and a release marked as a pre-release. `latest` and `X.Y` stay where they were.
- **A second workflow runs the checks on every push and pull request:** the backend's tests and Ruff, the frontend's type check, Biome, build and Playwright tests, the secret scan of [AGENTS.md](../../AGENTS.md#secrets) over the tree, and that the two packages name one version. Neither workflow holds a provider's key: the tests mock every outbound request, and the evals and the smoke checks stay the author's runs ([testing.md](../testing.md)).
- **GitHub Actions and GitHub's container registry are the build's two external services.** They get the public source and no instance's data. The only secret is the token that GitHub gives each run, with the right to write packages and releases, and, to the job that pushes the image, an identity token that Sigstore certifies for the signature. Each action is pinned by its commit, as the Dockerfile pins its images by digest, and so is the SBOM's scanner image.
- **The image says what it is.** Its labels hold the version, the commit, the source's address and the license, under the names of the OCI annotations. `/api/health` answers with the version beside the status, and Settings shows it, with a link to the source.
- **`SOURCE_URL` is where that link leads,** by default the repository at the version's tag. Whoever runs a changed version sets it to their own source, which is what the license's section 13 asks of them.
- **The install guide's `compose.yaml` pins the minor version,** `X.Y`, so that pulling the image again takes the fixes and nothing that needs a step by hand. From 1.0.0 it pins `X`.
- **An upgrade is a newer image over the same data directory.** The start applies the migrations ([ADR-0033](0033-one-image-with-sqlite.md)). An upgrade may skip releases, because the migrations run in order and a published one is never rewritten or removed. There is no way down: an older image does not start on a newer data directory, so the way back is the copy of the directory taken before the upgrade, which the guide of upgrades asks for ([running.md](../running.md#upgrading)).
- **The versions so far:** 0.1.0 is the app before the move to self-hosting, on Postgres, Render and Supabase. It gets a tag and no image. 0.2.0 is the first image, the app of [ADR-0033](0033-one-image-with-sqlite.md) and [ADR-0034](0034-password-accounts-and-an-instance-key.md), and no release carries a catalog of 0.1.0 over ([backlog](../backlog.md#data-that-no-longer-fits-the-model)). 0.3.0 is the app of [ADR-0043](0043-accounts-with-passkeys-alone.md), with passkeys and no password, and its migrations carry a catalog of 0.2.0 over. 0.4.0 adds an item's quantity, and opens a catalog of 0.3.0 with no step by hand. 0.5.0 adds the background blur of a photo by a model in the image, which wants 1 GB of memory ([ADR-0044](0044-background-blur-by-a-model-in-the-image.md)), and opens a catalog of 0.4.0 with no step by hand. 0.6.0 adds a capture of up to ten photos, *Ask about it* and the weather's line above an answer, all in the browser or the API's answers, and opens a catalog of 0.5.0 with no step by hand. 0.6.1, the first patch release, fixes the review's crops, which took an iPhone's page past its memory. 0.7.0 gives every thing a purchase date, and its migration dates on the day it was added each thing whose date was unknown.
- **The app never looks for a newer version.** That would be a request from every instance to GitHub, and nothing leaves an instance but what the README names. Whoever runs one watches the repository's releases, or has a tool of their own follow the registry.
- **Only the latest release gets fixes,** security fixes included. `SECURITY.md` says so.

## Consequences

- **An instance can be pinned, upgraded knowingly and named in a report.**
- **A release costs the author a command, a commit and a tag,** and the workflow does the rest.
- **A version lives in five files and the Compose file,** which is what the script is for. One edited by hand drifts, and the workflows refuse it.
- **The changelog is one more file to keep true,** beside the help and the `AGENTS.md` files. A change that skips its line is missing from the release's notes.
- **The checks run somewhere other than the author's machine,** on every push. They need what the tests need, a browser for Playwright and no database server ([ADR-0033](0033-one-image-with-sqlite.md)).
- **The arm64 image is built on a machine that the author never sees.** The workflow starts it once and asks for its version, and nothing else tries it before it is published.
- **`latest` moves with every release,** those that need a step by hand included. The install guide pins a version for that reason, and says so.
- **A changed instance names its source only if whoever runs it sets `SOURCE_URL`.** The app cannot tell that it was changed.
- **GitHub may create the image's package private.** That of the first release came out public and linked to the repository.
- **A published tag stays where it is.** A release that went out wrong gets a patch release after it, never a tag moved to another commit, because instances and registries hold what the tag named.
- **Nothing is published before the repository is public,** and making it public is the author's step ([roadmap](../roadmap.md#stage-9-the-self-hosted-release)).
