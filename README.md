# PREMIUM STORE BOT

Telegram Premium Store bot + web admin panel. The original bot and admin-panel
logic from `PREMIUM STORE.py` is kept in `bot.py`.

## Files
- `bot.py` — complete Telegram bot, SQLite database, payment screenshot flow,
  key generator, and FastAPI admin panel.
- `requirements.txt` — Python dependencies.
- `README.md` — setup instructions.

## 1. Install dependencies
Use Python 3.10 or newer:

```bash
pip install -r requirements.txt
```

## 2. Set environment variables

Do not paste your bot token into public source code or upload it to GitHub.
Set these variables in your hosting provider's **Environment Variables / Secrets**
section:

| Variable | Example | Required |
|---|---|---|
| `BOT_TOKEN` | token from @BotFather | Yes |
| `ADMIN_IDS` | `123456789,987654321` | Yes |
| `ADMIN_PASSWORD` | a long unique password | Yes |
| `UPI_ID` | `name@upi` | No |
| `UPI_NAME` | `Premium Store` | No |
| `SUPPORT_CONTACT` | `@your_support` | No |
| `PORT` | `8000` | No; host may provide this |
| `HOST` | `0.0.0.0` | No |

`ADMIN_IDS` must contain numeric Telegram user IDs separated by commas.
The current default admin ID in the source is `7422190601`; change it in the
hosting environment if needed.

## 3. Start
Run:

```bash
python bot.py
```

The process starts Telegram polling and the FastAPI admin panel together.
The web panel listens on the host-provided `PORT` (or 8000 by default).
If your hosting platform requires a web service port, configure it to use
the same `PORT`.

## 4. Important notes
- The bot uses manual UPI payment. Users send a payment screenshot and an
  admin approves/rejects it.
- SQLite data is stored in `store.db`; payment screenshots are stored in `shots/`.
  Use persistent storage on your host or these may be lost after redeploy.
- The admin panel uses HTTP Basic authentication. Set a strong `ADMIN_PASSWORD`.
  Put the panel behind HTTPS/restricted access if your host exposes it publicly.
- The source file that was uploaded contained a Telegram bot token. Treat that
  token as exposed: revoke/regenerate it with @BotFather and use the new token
  only as the `BOT_TOKEN` secret. Do not reuse the exposed token.
