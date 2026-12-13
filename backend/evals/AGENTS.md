# AGENTS.md — backend/evals

The code map of `evals/`. [backend/AGENTS.md](../AGENTS.md) holds the backend's commands and rules, and this file never repeats them.

## Code map

- `evals/recognition/`: the recognition eval, a candidate model beside the configured one on the three photos of `images/`. It spends credits. `results/` holds the author's runs, and git ignores their `report.html`.
- `evals/smoke/`: the smoke checks, a request or two per feature that calls a model, through the app's API on the seed, judged by loose rules. They spend credits, their setup's embeddings included. A new check goes in `checks.py`. `run.py` makes a throwaway data directory with a sign-up password of its own, loads the seed, signs in to its account with a recovery code and a passkey of `evals/authenticator.py`, serves the app in the run's own process over ASGI, and starts no check once the spend reaches `--max-cost-usd`.
- `evals/authenticator.py`: `FakeAuthenticator`, a passkey in software, which answers the server's options as a browser does. The backend's tests sign in with it too, since the evals import nothing from `tests/`.
- `evals/vectors/`: the vectors eval, what the searches lose when the stored vectors shrink. `run.py` embeds the seed and the queries of `cases.json`, which spends credits, and saves the vectors in a `.npz` file that git ignores. `--from` measures saved vectors again without a request.
- `evals/replaceable/`: the replaceable eval, the search for replaceable things on the seed against the answer key of `seed/README.md`, held as pairs in `cases.json`. `run.py --from` counts the key's pairs among those that `find_pairs()` proposes, around the settings' threshold, with no request. `--judge`, with `--max-cost-usd`, spends credits: it has `judge()` read those pairs, and compares the verdicts and the groups with the key.
