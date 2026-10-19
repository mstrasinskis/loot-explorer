"""Embed every item whose embedding entry is missing or stale, and every function of an item
whose embedding is missing or of another model, account by account.

Run `uv run python -m app.search.backfill` on a migrated database, after an embedding that failed
in the background, or after a change of EMBEDDING_MODEL or of the template. `--all` re-embeds
every item, not the functions, whose vectors a new model makes stale by itself. It spends credits,
and prints counts, tokens and cost, never an account ID.
"""

import argparse
import asyncio
import sys

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.commands import open_command, report_failure
from app.errors import ApiError
from app.llm.embeddings import OpenRouterEmbeddings
from app.models import Account
from app.search.functions import embed_account_functions
from app.search.index import EmbedCounts, embed_account


def summary(counts: EmbedCounts) -> str:
    return "\n".join(
        [
            f"Accounts: {counts.accounts}",
            f"Items: {counts.items}",
            f"Embedded: {counts.embedded}",
            f"Changed during their request, left for their next save or run: {counts.changed}",
            f"Functions embedded: {counts.functions}",
            *counts.summary_lines(),
        ]
    )


async def backfill(
    session: AsyncSession, embeddings: OpenRouterEmbeddings, *, everything: bool = False
) -> int:
    """Embed the accounts' items and their functions, print the summary, and return the exit
    status.

    The first failed request stops the run. The entries of the earlier requests stay.
    """
    counts = EmbedCounts()
    status = 0
    try:
        account_ids = (await session.scalars(select(Account.id).order_by(Account.id))).all()
        for account_id in account_ids:
            await embed_account(session, embeddings, account_id, counts, everything=everything)
            counts.functions += await embed_account_functions(
                session, embeddings, account_id, counts
            )
    except (ApiError, SQLAlchemyError) as error:
        status = report_failure(error, "backfill")
    print(summary(counts))
    return status


async def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.search.backfill",
        description="Embed the items whose embedding entry is missing or stale, and their "
        "functions without a current embedding. "
        "This spends OpenRouter credits.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        dest="everything",
        help="re-embed every item, current entries included",
    )
    args = parser.parse_args()
    async with open_command() as command, command.session() as session:
        return await backfill(session, command.embeddings, everything=args.everything)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
