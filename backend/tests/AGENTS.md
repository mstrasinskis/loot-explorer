# AGENTS.md — backend/tests

The code map of `tests/`, and the rules of writing a test. [backend/AGENTS.md](../AGENTS.md) holds the backend's commands and rules, and this file never repeats them.

## Code map

- `test_*.py`: one per module or route, named after it, such as `test_search_index.py` for `app/search/index.py`. `test_passkeys.py` covers the sign-ins and the confirmations too, `test_accounts.py` the creation, and `test_eval_*.py` the evals and the smoke checks. Read the file of the feature you change before adding a test.
- `conftest.py`: the fixtures.
  - `client`, through `without_accounts()`, serves the routes that store nothing, with no sign-in and no database.
  - `db_engine` is the test's copy of `migrated_database`. `db_connection` runs the test's own statements, each committed, and `db_session()` opens a session as the app does.
  - `app` and `api` run the app on the test's database, with `create_account()`, which creates through the options and a passkey of software as the start screen does, `bearer()` and `cookie()`. `api` keeps no cookie, so a request carries only the sign-in that the test sends. A module overrides `app_settings` for other settings. A request through `api` returns only after its background tasks.
  - `outbound` is the respx router of the outbound HTTP, with `embeddings_route` on it. A request that nothing mocks fails.
- `transactions.py`: the watch for a transaction left open during a call out. `api` fails the test for any call, to a provider or to a scripted model, made while the app's engine had a connection out of its pool.
- `helpers.py`, `items.py` and `photos.py`: request builders, bodies and images, `LOCAL_URL`, the address of a test client, `with_metadata()`, an image with every kind of metadata of its format, `signed_in_secret()`, the secret of a response's cookie, which no body holds, `load_by_url()`, a GET as an `<img>` sends it, and `stream_over_asgi()`.
- `background_blur.py`: a stand-in of IS-Net, whose mask is a photo's brightest channel, written where the app looks for the model's files with `write_model_files()`, with photos of two striped things on black.
- `assistant.py`: the seed in an account, a tool context, `ScriptedChatModel`, and `PacedChatModel`, which holds its calls until the test lets them answer.
- `knowledge.py`, `replaceable.py`, `passkeys.py`, `tracing.py`, `vectors.py`, `weather.py`, `commands.py` and `recordings.py`: the fixture library, a judge on OpenRouter's mocked route, the browser's steps of each passkey ceremony with `FakeAuthenticator` of `evals/authenticator.py`, a confirmation among them, `RecordingClient` with `tracing_through()`, `AccountRef`, Open-Meteo's bodies with `NOW`, the weather tests' clock, `run_on()` for the commands, and recordings in the browsers' containers.

## Rules

- Build the app with `create_app()` and settings from `make_settings`. Never construct `Settings` without `_env_file`, because that reads the real `backend/.env`.
- A client of the app takes `LOCAL_URL` as its base, or the address of its settings' `BASE_URL`: the API refuses any other Host, `TestClient`'s `testserver` included.
- Tests never reach the network. Mock every outbound request with respx, Open-Meteo's on `outbound` with the bodies of `tests/weather.py`, and use the dummy key of `conftest.py`.
- No test builds a `langsmith.Client`, which sends with `requests` from a thread of its own. A tracing test uses `RecordingClient`, through `tracing_through()` where a `Tracing` takes it, and `isolate_environment` removes LangSmith's variables.
- A test that watches a stream as it arrives, or a client that leaves, uses `stream_over_asgi()`. httpx's `ASGITransport` returns the body only at the end, and reports no disconnect before.
- Each test has a SQLite file of its own, a copy of one migrated once, and needs no Docker. A test that needs the database is async, with `pytest.mark.anyio`, and creates its accounts with `create_account()`.
- The test and the app write through connections of their own, and the database has one write lock. A test commits what it wrote before the app writes, and holds no transaction open across a request.
