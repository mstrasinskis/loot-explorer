# Contributing

Loot Explorer is kept by one person, for their own use first. An issue or a pull request is welcome; a small, focused one is the likeliest to be taken.

## Setup and checks

[Run it from source](README.md#run-it-from-source) in the README sets the app up from a clone, and [backend/README.md](backend/README.md) and [frontend/README.md](frontend/README.md) hold every setting, script and command. The checks that a change must pass, in `backend/`:

```bash
uv lock --check
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pytest -q
```

In `frontend/`, `npm run lint`, `npm run build`, which type-checks first, `npm run test:e2e`, and after the build `npm run test:built`, which starts the backend from `backend/` with uv; `npx playwright install chromium webkit` installs Playwright's browsers once. At the root, `python3 scripts/release.py --check` and `python3 -m unittest discover -s scripts`. The [Checks workflow](.github/workflows/checks.yml) runs them all on every push and pull request.

None of them needs a key or spends anything: the tests mock every outbound request, and the built app's test runs the backend with a made-up key and no provider reachable. The smoke checks and the evals of [docs/testing.md](docs/testing.md) call real models on an OpenRouter key and cost money, all but the first stage of the replaceable eval, which reads the vectors that one of them saved, and a contribution does not need them.

## Rules of a change

[AGENTS.md](AGENTS.md) holds the rules in full. The ones that a contribution meets most often:

- **Keep it to its task,** with no refactoring on the side. One coherent change per commit, and a move or a rename in a commit of its own.
- **Add a line under *Unreleased* in [CHANGELOG.md](CHANGELOG.md)** for anything that a person who runs the app or uses it would notice. The version is the author's to change, at a release.
- **Update the help,** in `backend/knowledge/help/`, when a change alters what a person sees: a flow, a screen or a control.
- **Keep the `AGENTS.md` files true:** a change that makes a statement in one wrong updates it.
- **A new dependency needs a license that lets its code go out under AGPL-3.0:** MIT, BSD, Apache-2.0, ISC, MPL-2.0 and LGPL do. For any other, ask in an issue first. A new external service needs an ADR.
- **No secrets.** Never commit a `.env` file, a key or a sign-in's secret, not even in a test. Before a commit, stage the change and run the scan of [AGENTS.md](AGENTS.md#secrets), which must print nothing.

## License

The code is under the [GNU Affero General Public License, version 3](LICENSE), `AGPL-3.0-only`, as are the knowledge base's texts and the pictures, and a contribution comes in under the same license. There is no agreement to sign: opening a pull request offers its change under that license.

## Reporting a bug

Open an issue with the *Bug* form, which asks for the version that *Version* at the end of Settings names, what you did, what happened and what you expected. An idea has a form of its own. Leave out your photos, your catalog's contents and any key, password or one-time code. A vulnerability goes through [SECURITY.md](SECURITY.md) instead, never a public issue.
