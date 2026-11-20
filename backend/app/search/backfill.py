"""Embed every item of an account, or of every account, whose embedding is missing or stale, and
every function of an item whose embedding is missing or of another model.

Run `uv run python -m app.search.backfill` on a migrated database, with ENCRYPTION_KEY set, after
an embedding that failed in the background, or after a change of EMBEDDING_MODEL or of the
template. The vectors are sealed by each account's key, which the instance's key unwraps
(ADR-0034), so it takes the name of one account, or runs over every account without one. `--all`
re-embeds every item, not the functions, whose vectors a new model makes stale by itself. It
spends credits, and prints counts, tokens and cost, never an account's content.
"""

import argparse
import asyncio
import sys

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.accounts import find_account
from app.auth.keys import InstanceKeyError, instance_wrapping_key, unwrap_account_key
from app.commands import open_command, report_failure
from app.crypto import Key, SealError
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
    session: AsyncSession,
    embeddings: OpenRouterEmbeddings,
    wrapping: Key,
    name: str | None,
    *,
    everything: bool = False,
) -> int:
    """Embed the items of the account of `name`, or of every account, and their functions, print
    the summary, and return the exit status.

    The first failed request stops the run. The vectors of the earlier requests stay.
    """
    if name is None:
        accounts = list(await session.scalars(select(Account).order_by(Account.created_at)))
    else:
        account = await find_account(session, name)
        if account is None:
            print("No account has this name, so the backfill did nothing.", file=sys.stderr)
            return 1
        accounts = [account]
    await session.commit()
    counts = EmbedCounts()
    status = 0
    try:
        for account in accounts:
            try:
                key = unwrap_account_key(wrapping, account.id, account.wrapped_key)
            except SealError:
                print(
                    "ENCRYPTION_KEY does not open the account keys, so the backfill stopped.",
                    file=sys.stderr,
                )
                status = 1
                break
            await embed_account(session, embeddings, key, account.id, counts, everything=everything)
            counts.functions += await embed_account_functions(
                session, embeddings, key, account.id, counts
            )
    except (ApiError, SQLAlchemyError) as error:
        status = report_failure(error, "backfill")
    print(summary(counts))
    return status


async def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.search.backfill",
        description="Embed the items of an account, or of every account, whose embedding is "
        "missing or stale, and their functions without a current embedding. This spends "
        "OpenRouter credits.",
    )
    parser.add_argument(
        "name", nargs="?", help="the account's name; without one, every account of the instance"
    )
    parser.add_argument(
        "--all",
        action="store_true",
        dest="everything",
        help="re-embed every item, current embeddings included",
    )
    args = parser.parse_args()
    async with open_command() as command, command.session() as session:
        try:
            wrapping = instance_wrapping_key(command.settings)
        except InstanceKeyError as error:
            print(error, file=sys.stderr)
            return 1
        return await backfill(
            session, command.embeddings, wrapping, args.name, everything=args.everything
        )


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
