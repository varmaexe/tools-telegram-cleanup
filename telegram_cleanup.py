#!/usr/bin/env python3
"""
Finds chats whose only content is a "X joined Telegram" service message --
i.e. a contact that joined Telegram but you never actually talked to -- and
deletes those chats entirely. Any chat that has real conversation alongside
a join message is left completely untouched, even if the join message is
in there too. Uses your own account (Telethon userbot, not a Bot API bot).

Setup:
  1. python3 -m venv venv && source venv/bin/activate
  2. pip install -r requirements.txt
  3. python3 telegram_cleanup.py   # first run asks for your api_id/api_hash
                                    # (from https://my.telegram.org) once, then
                                    # saves them to a local .env file. Every
                                    # run after that is just this one command.

First run also opens an interactive login: it will ask for your phone number
and the login code Telegram sends you. This creates a local session file
(telegram_cleanup.session) so you don't have to log in again either.

SECURITY: never commit or share your .env file or your *.session file.
Both are tied to your personal Telegram account. The .gitignore shipped
alongside this script already excludes them.
"""

import argparse
import asyncio
import getpass
import os
import sys
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from telethon import TelegramClient
from telethon.errors import FloodWaitError
from telethon.tl.types import MessageActionContactSignUp

SESSION_NAME = "telegram_cleanup"
ENV_PATH = Path(__file__).resolve().parent / ".env"

USE_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")


class C:
    RESET = "\033[0m" if USE_COLOR else ""
    BOLD = "\033[1m" if USE_COLOR else ""
    DIM = "\033[2m" if USE_COLOR else ""
    CYAN = "\033[36m" if USE_COLOR else ""
    GREEN = "\033[32m" if USE_COLOR else ""
    YELLOW = "\033[33m" if USE_COLOR else ""
    RED = "\033[31m" if USE_COLOR else ""


def header(title, subtitle):
    line = "=" * 60
    print(f"{C.CYAN}{line}{C.RESET}")
    print(f"{C.CYAN}{C.BOLD}  {title}{C.RESET}{C.DIM}   [{subtitle}]{C.RESET}")
    print(f"{C.CYAN}{line}{C.RESET}\n")


def section(title):
    print(f"\n{C.DIM}{'-' * 60}{C.RESET}")
    print(f"{C.BOLD}{title}{C.RESET}")
    print(f"{C.DIM}{'-' * 60}{C.RESET}")


def progress_bar(current, total, width=28):
    filled = int(width * current / total) if total else width
    bar = "#" * filled + "-" * (width - filled)
    return f"{C.DIM}[{bar}] {current}/{total}{C.RESET}"


def phone_prompt():
    return input("Phone number, WITH country code, e.g. +14155552671: ").strip()


def code_prompt():
    return input("Login code Telegram just sent you: ").strip()


def password_prompt():
    return getpass.getpass("Two-factor password (leave blank if you don't have one): ")


def get_credentials():
    api_id = os.environ.get("TG_API_ID")
    api_hash = os.environ.get("TG_API_HASH")
    if api_id and api_hash:
        return api_id, api_hash

    print("No Telegram API credentials found.")
    print("Get your own at https://my.telegram.org -> API Development Tools.\n")
    api_id = input("api_id: ").strip()
    api_hash = input("api_hash: ").strip()

    save = input(f"Save these to {ENV_PATH} for future runs? [Y/n]: ").strip().lower()
    if save in ("", "y", "yes"):
        with open(ENV_PATH, "a") as f:
            f.write(f"TG_API_ID={api_id}\nTG_API_HASH={api_hash}\n")
        print(f"Saved. Never share or commit {ENV_PATH.name} — it's yours only.\n")

    return api_id, api_hash


async def find_join_messages(client, chat):
    found = []
    scanned = 0
    async for message in client.iter_messages(chat):
        scanned += 1
        if scanned % 500 == 0:
            print(f"    ...scanned {scanned} messages so far", end="\r", flush=True)
        if message.action and isinstance(message.action, MessageActionContactSignUp):
            found.append(message)
    if scanned >= 500:
        print(" " * 40, end="\r")
    return found, scanned


async def run(delete: bool):
    mode = "DELETE" if delete else "DRY RUN"
    header("TELEGRAM CLEANUP", mode)

    api_id, api_hash = get_credentials()
    if not api_id or not api_hash:
        sys.exit("api_id and api_hash are required.")

    client = TelegramClient(SESSION_NAME, int(api_id), api_hash)
    print(f"{C.DIM}Connecting to Telegram...{C.RESET}")
    await client.start(phone=phone_prompt, code_callback=code_prompt, password=password_prompt)
    me = await client.get_me()
    print(f"{C.GREEN}✓{C.RESET} Logged in as {C.BOLD}{me.first_name}{C.RESET} (@{me.username or me.id})\n")

    empty_chats_found = 0
    chats_deleted = 0
    chats_with_convo = 0

    print(f"{C.DIM}Fetching chat list...{C.RESET}")
    all_dialogs = [d async for d in client.iter_dialogs()]

    # "X joined Telegram" service messages only ever occur in private 1-on-1
    # chats with real contacts -- never in groups, channels, or bot chats.
    # Skipping those avoids scanning the (usually much larger) group history
    # for something that can't be there.
    dialogs = [
        d for d in all_dialogs
        if d.is_user and not getattr(d.entity, "bot", False)
    ]
    skipped = len(all_dialogs) - len(dialogs)
    print(f"{len(all_dialogs)} chats total  {C.DIM}->{C.RESET}  "
          f"{C.BOLD}{len(dialogs)}{C.RESET} private contact chats to scan  "
          f"{C.DIM}({skipped} groups/channels/bots skipped){C.RESET}\n")

    empty_names = []

    for i, dialog in enumerate(dialogs, start=1):
        chat = dialog.entity
        print(f"\r{progress_bar(i, len(dialogs))} {C.DIM}{dialog.name[:30]:<30}{C.RESET}", end="", flush=True)

        try:
            matches, scanned = await find_join_messages(client, chat)
        except FloodWaitError as e:
            print(f"\n{C.YELLOW}Rate limited by Telegram, waiting {e.seconds}s...{C.RESET}")
            await asyncio.sleep(e.seconds)
            matches, scanned = await find_join_messages(client, chat)

        if not matches:
            continue

        if scanned > len(matches):
            # Real conversation exists alongside the join message -- leave it alone.
            chats_with_convo += 1
            continue

        empty_chats_found += 1
        empty_names.append(dialog.name)
        if delete:
            await client.delete_dialog(chat)
            chats_deleted += 1

    print("\r" + " " * 70 + "\r", end="")

    if empty_names:
        section("EMPTY CHATS (join message only)")
        for name in empty_names:
            tag = f"{C.RED}deleted{C.RESET}" if delete else f"{C.YELLOW}would delete{C.RESET}"
            print(f"  {C.DIM}-{C.RESET} {name:<30} {tag}")

    section("SUMMARY")
    print(f"  {'Empty chats found':<28} {C.BOLD}{empty_chats_found}{C.RESET}")
    print(f"  {'Left untouched (has convo)':<28} {C.BOLD}{chats_with_convo}{C.RESET}")
    if delete:
        print(f"  {'Chats deleted':<28} {C.GREEN}{C.BOLD}{chats_deleted}{C.RESET}")
    else:
        print(f"\n  {C.YELLOW}Dry run — nothing deleted.{C.RESET} Re-run with --delete to remove them.")

    await client.disconnect()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--delete", action="store_true", help="Actually delete the empty chats (default: dry run only)")
    args = parser.parse_args()

    try:
        asyncio.run(run(delete=args.delete))
    except KeyboardInterrupt:
        print("\n\nStopped. No further chats will be scanned.")
        print("Anything already reported above as deleted was deleted; nothing else was touched.")
        sys.exit(1)
