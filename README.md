# tools-telegram-cleanup

Cleans up "X joined Telegram" clutter in your chat list. It only deletes
chats whose **entire** content is that one service message — a contact who
joined but you never actually talked to. If a chat has any real conversation
alongside the join message, it's left completely untouched, message and all.

Runs as *your own* Telegram account (a "userbot" via [Telethon](https://docs.telethon.dev)),
not a Bot API bot — regular bots can't see or touch your existing chat history.

Only scans your private 1-on-1 contact chats (never groups, channels, or bots),
since that's the only place these messages can appear.

## Setup (one time)

1. Get your own API credentials (free) at https://my.telegram.org →
   **API Development Tools** → create an app → note the `api_id` and `api_hash`.

2. Clone and install:
   ```bash
   git clone https://github.com/varmaexe/tools-telegram-cleanup.git
   cd tools-telegram-cleanup
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

3. Run it:
   ```bash
   python3 telegram_cleanup.py
   ```
   The first run will:
   - Ask for your `api_id` / `api_hash` and offer to save them to a local
     `.env` file (never committed — see Security below). Skip this prompt
     every future run.
   - Ask for your **phone number, including the country code** (e.g.
     `+14155552671`), then the login code Telegram sends you, and your
     2FA password if you have one. This creates a local `telegram_cleanup.session`
     file so you won't have to log in again.

   Every run after the first is just `python3 telegram_cleanup.py`.

## Usage

By default the script runs as a **dry run** — it only lists which chats it
would delete, nothing is removed:

```bash
python3 telegram_cleanup.py
```

Only chats made up of nothing but a join message are listed. Chats with any
real conversation are counted separately in the summary and never touched.

Once you've checked the output and you're happy, actually delete:

```bash
python3 telegram_cleanup.py --delete
```

You can interrupt any run safely with `Ctrl+C` — anything already reported
as deleted stayed deleted, everything after that point is left untouched.

## Security

This script needs sensitive material that is tied to **your personal
Telegram account**:

| File | What it is | Never do this |
|---|---|---|
| `.env` | Your `api_id`/`api_hash` | Commit it, paste it publicly, or share it |
| `telegram_cleanup.session` | An authenticated login session — equivalent to being logged into your account | Commit it, paste it publicly, or share it |

Both are excluded by `.gitignore` already. If you fork or copy this repo,
double check `git status` before your first commit to make sure neither file
is staged.

Each person who runs this script needs their **own** `api_id`/`api_hash` and
their own login — there is no way to make it "zero-config" for other users
without exposing your account, so don't try to bake credentials into the
script itself.

## Why it scans message history at all

Telegram's API has no server-side filter for "contact joined" service
messages, so the script has to walk each qualifying chat's message history
client-side to find them. It prints live progress per chat so it never looks
frozen, and automatically waits out any rate limiting Telegram applies
(`FloodWaitError`) instead of crashing.
