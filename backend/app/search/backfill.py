"""Embed every item whose embedding entry is missing or stale, account by account.

Run `uv run python -m app.search.backfill` on a migrated database, after an embedding that failed
in the background, or after a change of EMBEDDING_MODEL or of the template. `--all` re-embeds
every item. It spends credits, and prints counts, tokens and cost, never an account ID.
"""

import argparse
import asyncio
import sys

import httpx
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db import create_engine
from app.errors import ApiError
from app.llm.embeddings import OpenRouterEmbeddings
from app.models import Account
from app.search.index import EmbedCounts, embed_account


def summary(counts: EmbedCounts) -> str:
    return "\n".join(
        [
            f"Accounts: {counts.accounts}",
            f"Items: {counts.items}",
            f"Embedded: {counts.embedded}",
            f"Changed during their request, left for their next save or run: {counts.changed}",
            f"Requests: {counts.requests}",
            f"Tokens: {counts.tokens}",
            f"Cost: {counts.cost_cents:.6f} cents",
        ]
    )


async def backfill(
    session: AsyncSession, embeddings: OpenRouterEmbeddings, *, everything: bool = False
) -> int:
    """Embed the accounts' items, print the summary, and return the exit status.

    The first failed request stops the run. The entries of the earlier requests stay.
    """
    counts = EmbedCounts()
    status = 0
    try:
        account_ids = (await session.scalars(select(Account.id).order_by(Account.id))).all()
        for account_id in account_ids:
            await embed_account(session, embeddings, account_id, counts, everything=everything)
    except ApiError as error:
        print(f"Embedding failed, so the backfill stopped: {error.message}", file=sys.stderr)
        status = 1
    except SQLAlchemyError as error:
        # Only the type, because a database error's message can hold an account ID.
        print(
            f"The database failed, so the backfill stopped: {type(error).__name__}", file=sys.stderr
        )
        status = 1
    print(summary(counts))
    return status


async def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.search.backfill",
        description="Embed the items whose embedding entry is missing or stale. "
        "This spends OpenRouter credits.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        dest="everything",
        help="re-embed every item, current entries included",
    )
    args = parser.parse_args()
    settings = Settings()
    engine = create_engine(settings)
    try:
        async with (
            AsyncSession(engine, expire_on_commit=False) as session,
            httpx.AsyncClient() as http_client,
        ):
            embeddings = OpenRouterEmbeddings(http_client, settings)
            return await backfill(session, embeddings, everything=args.everything)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
