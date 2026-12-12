"""Print a recovery code for an account whose person reaches no passkey of it (ADR-0043).

Run `uv run python -m app.auth.recovery_code NAME` on the instance's database. It prints a
one-time code that lives an hour, in place of the account's last code. On the start screen,
*Use a code* takes the name and the code, makes a passkey of the device and signs it in, and every
other sign-in of the account ends then. Printing a code ends no sign-in.
"""

import argparse
import asyncio
import sys
from datetime import UTC, datetime

from app.auth.accounts import find_account
from app.auth.one_time_codes import set_recovery_code, show_code
from app.commands import open_command


def print_recovery_code(name: str, code: str) -> None:
    print(f"A recovery code for {name}, which lives an hour: {show_code(code)}")
    print(
        "On the start screen, Use a code takes the name and this code, and adds a passkey of the "
        "device. Every other device signs out then."
    )


async def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m app.auth.recovery_code",
        description="Print a recovery code for an account, which adds a passkey of a device.",
    )
    parser.add_argument("name", help="the account's name, whatever its case")
    args = parser.parse_args()
    async with open_command() as command, command.session() as session:
        account = await find_account(session, args.name)
        if account is None:
            print("No account has this name.", file=sys.stderr)
            return 1
        code = await set_recovery_code(session, account.id, datetime.now(UTC))
    print_recovery_code(account.name, code)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
