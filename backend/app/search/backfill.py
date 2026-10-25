"""Embed every item of one account whose embedding is missing or stale, and every function of an
item whose embedding is missing or of another model.

Run `uv run python -m app.search.backfill` on a migrated database, after an embedding that failed
in the background, or after a change of EMBEDDING_MODEL or of the template. The vectors are sealed
by the account's key, which only its token unwraps (ADR-0028), so the command reads the token from
stdin, typed without an echo at a terminal or piped, never from its arguments. `--all` re-embeds
every item, not the functions, whose vectors a new model makes stale by itself. It spends credits,
and prints counts, tokens and cost, never the token or an account ID.
"""

import argparse
import asyncio
import getpass
import sys

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.service import find_account
from app.commands import open_command, report_failure
from app.crypto import unwrap_key
from app.errors import ApiError
from app.llm.embeddings import OpenRouterEmbeddings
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


def read_token() -> str:
    """The account's token from stdin: typed without an echo at a terminal, or piped."""
    if sys.stdin.isatty():
        return getpass.getpass("The account's token: ").strip()
    return sys.stdin.readline().strip()


async def backfill(
    session: AsyncSession, embeddings: OpenRouterEmbeddings, token: str, *, everything: bool = False
) -> int:
    """Embed the items of the account that `token` belongs to and their functions, print the
    summary, and return the exit status.

    The first failed request stops the run. The vectors of the earlier requests stay.
    """
    account = await find_account(session, token)
    if account is None:
        print("No account has this token, so the backfill did nothing.", file=sys.stderr)
        return 1
    key = unwrap_key(token, account.id, account.wrapped_key)
    counts = EmbedCounts()
    status = 0
    try:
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
        description="Embed the items of one account whose embedding is missing or stale, and "
        "their functions without a current embedding. It reads the account's token from stdin. "
        "This spends OpenRouter credits.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        dest="everything",
        help="re-embed every item, current embeddings included",
    )
    args = parser.parse_args()
    token = read_token()
    async with open_command() as command, command.session() as session:
        return await backfill(session, command.embeddings, token, everything=args.everything)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
