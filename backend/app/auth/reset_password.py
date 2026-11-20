"""Set a new password for an account whose person forgot theirs.

Run `uv run python -m app.auth.reset_password NAME` on the instance's database. It asks for the
new password twice at the terminal, without an echo, or reads it from the first line of stdin,
stores its hash and ends every sign-in of the account, so that each device signs in again with
the new password (ADR-0034). The account key stays as it is: the instance's key wraps it, not
the password.
"""

import argparse
import asyncio
import sys

from app.auth.accounts import find_account, set_password
from app.auth.passwords import hash_password
from app.commands import open_command, read_new_password


async def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.auth.reset_password",
        description="Set a new password for an account and end its sign-ins.",
    )
    parser.add_argument("name", help="the account's name, whatever its case")
    args = parser.parse_args()
    async with open_command() as command, command.session() as session:
        account = await find_account(session, args.name)
        await session.commit()
        if account is None:
            print("No account has this name.", file=sys.stderr)
            return 1
        password = read_new_password()
        if password is None:
            return 1
        await set_password(session, account.id, await hash_password(password), keep=None)
    print(f"Set a new password for {account.name}. Every device signs in again.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
