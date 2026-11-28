# LEON Files Bot — Setup

This package contains:

- `bot.py` — the complete bot source code transferred from `leonxfiles2.py`
- `requirements.txt` — Python dependencies
- `README.md` — setup and run instructions

## 1. Add your NEW bot token

The token that was present in the original uploaded source has been removed for security.
Because it was exposed in source code, revoke/regenerate it using **@BotFather** before deployment.

Set the new token as an environment variable:

```bash
export BOT_TOKEN="PASTE_YOUR_NEW_BOT_TOKEN_HERE"
```

Alternatively, create a file named `token.txt` in the same folder as `bot.py` and put only your new token inside it. Do not share or upload that file publicly.

## 2. Install dependencies

```bash
python -m pip install -r requirements.txt
```

## 3. Start the bot

```bash
python bot.py
```

The bot creates `database.db` automatically when it starts.

## Hosting notes

- Set `BOT_TOKEN` in your hosting provider's environment/secrets settings.
- Keep `database.db` persistent if you want user balances, files, and settings to survive restarts.
- The configured owner ID and channel settings are still the values from the source. Review them in `bot.py` before deploying.
- The bot uses polling; do not run multiple copies with the same token at the same time.
