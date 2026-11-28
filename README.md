
# Telegram Python Hosting Bot (Docker)

A multi-user Telegram bot that accepts `main.py` + `requirements.txt` and runs each
submitted project in a separate Docker container. Includes user commands and admin
commands.

## Requirements

- Linux VPS with Docker Engine installed and running
- Python 3.10+ if running the bot directly, or Docker Compose
- Telegram bot token from `@BotFather`
- Your numeric Telegram user ID for `ADMIN_IDS`

## Quick start (recommended: run the bot directly on the VPS)

1. Install Docker Engine and make sure `docker ps` works.
2. Copy this folder to your VPS.
3. Create a virtual environment and install bot dependencies:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

4. Create `.env` from `.env.example` and set `BOT_TOKEN` and `ADMIN_IDS`.
5. Export the variables and start the bot:

   ```bash
   set -a
   source .env
   set +a
   python bot.py
   ```

For production, use systemd or another process supervisor to keep the bot running.

## Alternative: Docker Compose

Build and run the bot:

```bash
cp .env.example .env
# edit .env
docker compose up -d --build
```

The bot container mounts the Docker socket so it can create user containers.
**Docker socket access is effectively root access to the VPS.** Only run this bot
with code you have reviewed and protect the admin account/token. A compromise of
the bot process can compromise the host.

## Telegram usage

- `/start` — help
- `/deploy` — begin an upload; send one `.py` file and then `requirements.txt`
- `/myjobs` — list your jobs
- `/stop JOB_ID` — stop your own job
- `/delete JOB_ID` — stop and delete your own job files
- `/cancel` — cancel an unfinished upload

Admin-only:
- `/users` — users that have jobs
- `/jobs` — recent jobs
- `/adminstop JOB_ID` — stop any user's job

The bot starts a job after both files have arrived. If there are no dependencies,
upload an empty `requirements.txt`.

## Important security notes

- Uploaded code is arbitrary code. Docker isolation reduces risk but is not a
  perfect security boundary. For a public multi-tenant service, use a dedicated
  VPS/VM, keep Docker patched, and consider stronger isolation (gVisor, Kata
  Containers, or separate VMs).
- The bot needs access to `/var/run/docker.sock`. Anyone who can control the bot
  process or its Docker API can effectively control the host.
- Containers have memory, CPU and PID limits, dropped Linux capabilities,
  `no-new-privileges`, read-only root filesystem, temporary `/tmp`, and no
  published ports. User jobs have outbound network access for pip and their code.
- No ports are published, so hosted scripts are background workers/bots, not
  public web servers. Do not expose arbitrary user ports without an authenticated
  reverse proxy and per-user routing.
- Package validation blocks obvious pip flags/URLs, but package names can still
  resolve to malicious packages. Consider an allowlist for public hosting.
- This starter does not provide billing, log streaming, persistent job restart
  reconciliation, or a web dashboard.
- Set a strict VPS firewall, monitor disk usage, back up `data/`, and rotate
  credentials if they leak.

## Operational notes

- The default per-user active job cap is 3.
- Each job gets 256 MB RAM, 0.5 CPU, 64 PIDs, and 128 MB temporary storage.
- Tune `.env` values to match your VPS capacity. Avoid raising limits without
  monitoring the host.
- `data/` contains the SQLite database and uploaded source files.
