#!/usr/bin/env python3
"""
Finds and deletes "X joined Telegram" service messages across your Telegram
chats, using your own account (Telethon userbot, not a Bot API bot).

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
import os
import sys
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from telethon import TelegramClient
from telethon.tl.types import MessageActionContactSignUp

SESSION_NAME = "telegram_cleanup"
ENV_PATH = Path(__file__).resolve().parent / ".env"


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
    async for message in client.iter_messages(chat):
        if message.action and isinstance(message.action, MessageActionContactSignUp):
            found.append(message)
    return found


async def run(delete: bool, purge_empty: bool):
    api_id, api_hash = get_credentials()
    if not api_id or not api_hash:
        sys.exit("api_id and api_hash are required.")

    client = TelegramClient(SESSION_NAME, int(api_id), api_hash)
    await client.start()

    total_found = 0
    total_deleted = 0
    chats_purged = 0

    async for dialog in client.iter_dialogs():
        chat = dialog.entity
        matches = await find_join_messages(client, chat)
        if not matches:
            continue

        total_found += len(matches)
        print(f"[{dialog.name}] {len(matches)} 'joined Telegram' message(s)")

        if delete:
            await client.delete_messages(chat, [m.id for m in matches])
            total_deleted += len(matches)

            if purge_empty:
                remaining = await client.get_messages(chat, limit=1)
                if not remaining:
                    await client.delete_dialog(chat)
                    chats_purged += 1
                    print(f"  -> chat is now empty, removed from chat list")

    print()
    if delete:
        print(f"Deleted {total_deleted} message(s) across chats.")
        if purge_empty:
            print(f"Purged {chats_purged} now-empty chat(s).")
    else:
        print(f"Dry run: found {total_found} message(s) that would be deleted.")
        print("Re-run with --delete to actually remove them.")

    await client.disconnect()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--delete", action="store_true", help="Actually delete the messages (default: dry run only)")
    parser.add_argument("--purge-empty", action="store_true", help="Also remove chats that become empty after deletion (only with --delete)")
    args = parser.parse_args()

    asyncio.run(run(delete=args.delete, purge_empty=args.purge_empty))
