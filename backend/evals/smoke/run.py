"""The smoke checks: every feature that calls a model, once or twice, through the app's API on the
seed catalog in a throwaway database, judged by loose rules. They say whether the app still works
after a change to a prompt, a model or the code, and measure no quality.

They call OpenRouter and Open-Meteo and spend credits, so only the author starts them. Run them
in backend/:

    uv run python -m evals.smoke.run --max-cost-usd 0.30

The run makes a temporary data directory and migrates a new database in it, loads the seed into
an account and ingests the library, then serves the app in this process and sends each check of
evals/smoke/checks.py its requests, signed in to the seed account with its name and password. The
instance gets an instance key and a sign-up password of its own, made for the run. Once the spend
reaches the cap, it starts no further check. It writes results/<date>-<commit>.md.
"""

import argparse
import asyncio
import math
import secrets
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import httpx
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import async_sessionmaker

from app import seed
from app.auth.accounts import set_chat_mode
from app.auth.dependencies import CLIENT_HEADER_VALUE
from app.auth.keys import instance_wrapping_key
from app.auth.passwords import hash_password
from app.catalog.photos import DirectoryPhotoStore
from app.config import BACKEND_DIR, Settings
from app.db import create_engine
from app.errors import ApiError
from app.knowledge.chunking import CHUNK_SETTING, LIBRARY_DIR, chunk_library
from app.knowledge.ingest import IngestCounts, ingest
from app.llm.embeddings import InputType, OpenRouterEmbeddings
from app.main import create_app
from app.schemas import Usage
from evals.smoke.checks import CHECKS, Check, Failed, Outcome, Smoke
from evals.smoke.database import migrate

EVAL_DIR = Path(__file__).resolve().parent
# The name of the account that the seed loads into
SEED_NAME = "smoke"


class CountingEmbeddings(OpenRouterEmbeddings):
    """The setup's embeddings, adding up what they billed."""

    cost_cents = 0.0

    async def embed(
        self, texts: Sequence[str], *, input_type: InputType
    ) -> tuple[list[list[float]], Usage | None]:
        vectors, usage = await super().embed(texts, input_type=input_type)
        if usage is not None:
            self.cost_cents += usage.cost_cents
        return vectors, usage


@dataclass
class CheckRun:
    name: str
    failures: list[str]
    shown: str
    seconds: float
    cost_usd: float

    @property
    def passed(self) -> bool:
        return not self.failures


@dataclass
class Results:
    setup_usd: float
    checks: list[CheckRun] = field(default_factory=list)
    # Whether the cost cap stopped the run before its last check
    stopped: bool = False

    @property
    def spent_usd(self) -> float:
        return self.setup_usd + sum(check.cost_usd for check in self.checks)


async def prepare(settings: Settings) -> tuple[str, float]:
    """Migrate the database of `settings`, load the seed into the account of `SEED_NAME`, in the
    quick mode, and ingest the library. Returns the account's password, made for the run, and what the
    embeddings cost."""
    password = secrets.token_urlsafe(24)
    engine = create_engine(settings)
    try:
        await migrate(engine)
        async with httpx.AsyncClient(timeout=settings.openrouter_timeout_seconds) as http_client:
            embeddings = CountingEmbeddings(http_client, settings)
            # As the app's sessions, because the service functions read objects after a commit.
            sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
            async with sessionmaker() as session:
                account = await seed.load_seed(
                    session,
                    DirectoryPhotoStore(settings.photo_dir),
                    embeddings,
                    instance_wrapping_key(settings),
                    SEED_NAME,
                    await hash_password(password),
                )
                # The quick mode, so that the chats run on CHAT_MODEL, the model that the
                # results name, and not on the thorough model of a new account
                await set_chat_mode(session, account.id, "quick")
            chunks = chunk_library(LIBRARY_DIR, CHUNK_SETTING)
            await ingest(engine, embeddings, chunks, IngestCounts())
    finally:
        await engine.dispose()
    return password, embeddings.cost_cents / 100


async def spent_usd(smoke: Smoke) -> float:
    """What the app recorded for the checks' accounts."""
    total_cents = 0.0
    for secret in smoke.secrets:
        response = await smoke.api.get("/api/usage", headers={"Authorization": f"Bearer {secret}"})
        response.raise_for_status()
        total_cents += response.json()["totalCents"]
    return total_cents / 100


async def run_check(check: Check, smoke: Smoke) -> Outcome:
    """The check's outcome. A request that failed, or an answer that the check could not read,
    fails the check, and the run goes on."""
    try:
        return await check(smoke)
    except Failed as failure:
        return Outcome([str(failure)], "")
    except (KeyError, IndexError, TypeError, ValueError) as error:
        return Outcome([f"the answer has another shape: {type(error).__name__} {error}"], "")


async def run_all(
    smoke: Smoke,
    checks: Mapping[str, Check],
    setup_usd: float,
    max_cost_usd: float,
    report: Callable[[str], None],
) -> Results:
    """Run each check in turn, until the spend reaches `max_cost_usd`."""
    results = Results(setup_usd)
    for name, check in checks.items():
        before = await spent_usd(smoke)
        if setup_usd + before >= max_cost_usd:
            results.stopped = True
            report("The cost cap stopped the run.")
            break
        started = time.perf_counter()
        outcome = await run_check(check, smoke)
        seconds = time.perf_counter() - started
        run = CheckRun(
            name, outcome.failures, outcome.shown, seconds, await spent_usd(smoke) - before
        )
        results.checks.append(run)
        verdict = "passed" if run.passed else f"failed: {'; '.join(run.failures)}"
        report(f"{name}: {verdict}. {run.seconds:.1f} s, ${run.cost_usd:.4f}")
    return results


async def run_smoke(
    settings: Settings, max_cost_usd: float, report: Callable[[str], None]
) -> Results:
    """Prepare the database of `settings`, then serve the app on it, sign in to the seed account
    and run the checks."""
    password, setup_usd = await prepare(settings)
    report(f"Loaded the seed and the library for ${setup_usd:.4f}")
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://smoke",
            headers={"X-Requested-With": CLIENT_HEADER_VALUE},
            timeout=None,
        ) as api,
    ):
        signed_in = await api.post(
            "/api/sign-ins/password", json={"name": SEED_NAME, "password": password}
        )
        signed_in.raise_for_status()
        secret = signed_in.json()["secret"]
        api.headers["Authorization"] = f"Bearer {secret}"
        assert settings.signup_password is not None
        smoke = Smoke(api, date.today(), [secret], settings.signup_password.get_secret_value())
        return await run_all(smoke, CHECKS, setup_usd, max_cost_usd, report)


def smoke_settings(settings: Settings, data_dir: Path) -> Settings:
    """The app's settings for the checks: the database and the photos in a temporary data
    directory, an instance key of the run's own, a sign-up password of the run's own for the
    account of the functions' check, no periodic jobs, no limit on the requests a minute, and the
    traces, with a LangSmith key, in the checks' project, apart from the app's runs."""
    return settings.model_copy(
        update={
            "data_dir": data_dir,
            "encryption_key": SecretStr(secrets.token_hex(32)),
            "encryption_key_previous": None,
            "signup_password": SecretStr(secrets.token_urlsafe(24)),
            "periodic_jobs": False,
            "model_requests_per_minute": 1000,
            "langsmith_project": f"{settings.langsmith_project}-evals",
        }
    )


def commit() -> str:
    """The commit that the run checked, with `-dirty` when tracked files differ from it."""
    try:
        head = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=BACKEND_DIR,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=BACKEND_DIR,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return f"{head}-dirty" if status else head


def results_path(eval_dir: Path, day: date, revision: str) -> Path:
    """results/<date>-<commit>.md, or with -2, -3 for another run of the same day and commit."""
    name = f"{day.isoformat()}-{revision}"
    path, number = eval_dir / "results" / f"{name}.md", 1
    while path.exists():
        number += 1
        path = eval_dir / "results" / f"{name}-{number}.md"
    return path


def render_summary(
    results: Results, settings: Settings, day: date, revision: str, max_cost_usd: float
) -> str:
    passed = sum(check.passed for check in results.checks)
    lines = [
        f"# Smoke checks, {day.isoformat()}",
        "",
        f"- **Commit:** `{revision}`",
        f"- **Models:** recognition `{settings.recognition_model}`, chat `{settings.chat_model}`, "
        f"embeddings `{settings.embedding_model}`, transcription `{settings.transcription_model}`, "
        f"privacy `{settings.privacy_model}`",
        f"- **Passed:** {passed} of {len(CHECKS)}",
        f"- **Cost:** ${results.spent_usd:.4f}, the setup's ${results.setup_usd:.4f} included, "
        f"with a cap of ${max_cost_usd:.2f}",
    ]
    if results.stopped:
        lines.append("- **The cost cap stopped the run early.**")
    lines += ["", "| Check | Result | Time | Cost |", "|-------|--------|-----:|-----:|"]
    lines += [
        f"| `{check.name}` | {'passed' if check.passed else 'failed'} "
        f"| {check.seconds:.1f} s | ${check.cost_usd:.4f} |"
        for check in results.checks
    ]
    failures = [
        f"- `{check.name}`: {'; '.join(check.failures)}."
        for check in results.checks
        if not check.passed
    ]
    lines += ["", "## Failures", "", *(failures or ["None."]), "", "## Answers"]
    for check in results.checks:
        lines += ["", f"**`{check.name}`**", ""]
        lines += [f"> {line}" for line in check.shown.splitlines() or ["(nothing)"]]
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m evals.smoke.run",
        description="Run the smoke checks on the seed catalog in a throwaway database, and write "
        "the summary. This spends OpenRouter credits.",
    )
    parser.add_argument(
        "--max-cost-usd",
        type=float,
        default=0.30,
        help="start no further check once the spend reaches this (default: 0.30)",
    )
    args = parser.parse_args(argv)
    if not (math.isfinite(args.max_cost_usd) and args.max_cost_usd > 0):
        parser.error("--max-cost-usd must be a positive number")
    return args


def main(argv: list[str] | None = None, *, settings: Settings | None = None) -> int:
    args = parse_args(argv)
    settings = settings or Settings()
    if not settings.openrouter_api_key:
        print("OPENROUTER_API_KEY is not set in backend/.env.", file=sys.stderr)
        return 1
    try:
        with tempfile.TemporaryDirectory() as data_dir:
            checked = smoke_settings(settings, Path(data_dir))
            results = asyncio.run(run_smoke(checked, args.max_cost_usd, print))
    except ApiError as error:
        print(f"The setup failed: {error.code} ({error.message})", file=sys.stderr)
        return 1
    day, revision = date.today(), commit()
    path = results_path(EVAL_DIR, day, revision)
    path.parent.mkdir(exist_ok=True)
    path.write_text(
        render_summary(results, checked, day, revision, args.max_cost_usd), encoding="utf-8"
    )
    passed = sum(check.passed for check in results.checks)
    print(f"Passed {passed} of {len(CHECKS)} checks for ${results.spent_usd:.4f}")
    print(f"Wrote {path}")
    return 0 if passed == len(CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main())
