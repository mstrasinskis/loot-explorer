"""Delete an account by its name, for whoever runs the instance (ADR-0043).

Run `uv run python -m app.auth.delete_account NAME` on the instance's database, while the server
runs or not. It says what the account holds and deletes it once the name is typed again: its
items with their photos, its notes, its conversation, its Before you buy sessions, its passkeys
and its sign-ins, which stop working at once. A backup taken before still holds it.
"""

import argparse
import asyncio
import sys

from app.auth.accounts import delete_account, find_account
from app.catalog.photos import PhotoStore
from app.catalog.service import count_items
from app.commands import open_command, read_line


async def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.auth.delete_account",
        description="Delete an account with everything it holds, once its name is typed again.",
    )
    parser.add_argument("name", help="the account's name, whatever its case")
    args = parser.parse_args()
    async with open_command() as command, command.session() as session:
        account = await find_account(session, args.name)
        if account is None:
            print("No account has this name.", file=sys.stderr)
            return 1
        items = await count_items(session, account.id)
        # The deletion's commit comes after a line of stdin, which no transaction waits for.
        await session.commit()
        print(
            f"{account.name} holds {items} {'thing' if items == 1 else 'things'}. Deleting it "
            "takes them with their photos, its notes, its conversation and its passkeys, and "
            "signs every device of it out. It cannot be undone, but a backup taken before "
            "still holds it."
        )
        typed = read_line("Type the name to delete it: ")
        if typed != account.name:
            print("The name was not typed, so nothing was deleted.", file=sys.stderr)
            return 1
        await delete_account(session, PhotoStore(command.settings.photo_dir), account.id)
    print(f"Deleted {account.name}.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
