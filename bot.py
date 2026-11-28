import asyncio
import logging
import os
import re
import sqlite3
import uuid
from pathlib import Path
from typing import Optional

import docker
from docker.errors import DockerException, NotFound
from telegram import Update
from telegram.ext import (
    Application, CommandHandler, ContextTypes, MessageHandler, filters
)

# ---------- Configuration ----------
BOT_TOKEN = os.environ["9031896332:AAHWSXKG1pKh6LPby8lhBtaRVnv9TX0O4IQ"]
ADMIN_IDS = {int(x.strip()) for x in os.getenv("8970077719", "").split(",") if x.strip()}
DATA_DIR = Path(os.getenv("DATA_DIR", "./data")).resolve()
DB_PATH = DATA_DIR / "hosting.sqlite3"
IMAGE = os.getenv("PYTHON_IMAGE", "python:3.12-slim")
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "2"))
MAX_REQUIREMENTS_LINES = int(os.getenv("MAX_REQUIREMENTS_LINES", "40"))
MAX_JOBS_PER_USER = int(os.getenv("MAX_JOBS_PER_USER", "3"))
MEMORY_LIMIT = os.getenv("MEMORY_LIMIT", "256m")
CPU_LIMIT = float(os.getenv("CPU_LIMIT", "0.50"))
PIDS_LIMIT = int(os.getenv("PIDS_LIMIT", "64"))
STARTUP_TIMEOUT = int(os.getenv("STARTUP_TIMEOUT", "180"))

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("hosting-bot")
DATA_DIR.mkdir(parents=True, exist_ok=True)
JOBS_DIR = DATA_DIR / "jobs"
JOBS_DIR.mkdir(exist_ok=True)

docker_client = docker.from_env()


# ---------- Database ----------
def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                job_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                chat_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                folder TEXT NOT NULL,
                container_id TEXT,
                status TEXT NOT NULL DEFAULT 'queued',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS pending_uploads (
                user_id INTEGER PRIMARY KEY,
                chat_id INTEGER NOT NULL,
                folder TEXT NOT NULL,
                py_path TEXT,
                req_path TEXT
            )
        """)


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


def get_pending(user_id: int):
    with db() as con:
        return con.execute(
            "SELECT * FROM pending_uploads WHERE user_id=?", (user_id,)
        ).fetchone()


def get_job(job_id: str):
    with db() as con:
        return con.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()


def user_jobs(user_id: int):
    with db() as con:
        return con.execute(
            "SELECT * FROM jobs WHERE user_id=? ORDER BY created_at DESC", (user_id,)
        ).fetchall()


def all_jobs():
    with db() as con:
        return con.execute("SELECT * FROM jobs ORDER BY created_at DESC").fetchall()


def set_job_status(job_id: str, status: str, container_id: Optional[str] = None):
    with db() as con:
        if container_id is None:
            con.execute("UPDATE jobs SET status=? WHERE job_id=?", (status, job_id))
        else:
            con.execute(
                "UPDATE jobs SET status=?, container_id=? WHERE job_id=?",
                (status, container_id, job_id),
            )


def active_count(user_id: int) -> int:
    with db() as con:
        return con.execute(
            "SELECT COUNT(*) FROM jobs WHERE user_id=? AND status IN ('starting','running')",
            (user_id,),
        ).fetchone()[0]


# ---------- Upload validation ----------
def safe_filename(name: str) -> str:
    # Only fixed filenames are accepted; never use user-provided paths.
    lower = Path(name or "").name.lower()
    if lower.endswith(".py"):
        return "main.py"
    if lower == "requirements.txt":
        return "requirements.txt"
    raise ValueError("Sirf .py aur requirements.txt files allowed hain.")


def validate_requirements(path: Path):
    raw = path.read_text("utf-8", errors="replace")
    lines = [line.strip() for line in raw.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    if len(lines) > MAX_REQUIREMENTS_LINES:
        raise ValueError(f"requirements.txt mein maximum {MAX_REQUIREMENTS_LINES} packages/lines allowed hain.")
    # Prevent pip flags, remote URLs, VCS installs, local paths and nested files.
    forbidden = ("-", "http://", "https://", "git+", "svn+", "file:", "../", "./", "\\")
    for line in lines:
        if any(token in line.lower() for token in forbidden):
            raise ValueError("requirements.txt mein URLs, git links, local paths ya pip options allowed nahi hain.")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+([<>=!~]{1,2}[A-Za-z0-9_.+*-]+)?(\[[A-Za-z0-9_,.-]+\])?", line):
            raise ValueError(f"Invalid package entry: {line[:80]}")


async def download_telegram_file(update: Update, context: ContextTypes.DEFAULT_TYPE, file_id: str, dest: Path):
    tg_file = await context.bot.get_file(file_id)
    if tg_file.file_size and tg_file.file_size > MAX_FILE_MB * 1024 * 1024:
        raise ValueError(f"File {MAX_FILE_MB} MB se chhoti honi chahiye.")
    await tg_file.download_to_drive(custom_path=str(dest))


# ---------- Docker job management ----------
def start_container(job_id: str, folder: Path):
    name = f"tg-host-{job_id}"
    # The user script and requirements are mounted read-only. The container has:
    # no Docker socket, no privileged mode, no added capabilities, resource caps,
    # a read-only root filesystem, a temporary writable /tmp, and no published ports.
    code = (
        "import subprocess,sys,os; "
        "req='/app/requirements.txt'; "
        "subprocess.check_call([sys.executable,'-m','pip','install','--disable-pip-version-check',"
        "'--no-warn-script-location','--no-cache-dir','--target=/tmp/site-packages','-r',req]); "
        "os.environ['PYTHONPATH']='/tmp/site-packages'; "
        "os.execv(sys.executable,[sys.executable,'/app/main.py'])"
    )
    container = docker_client.containers.run(
        IMAGE,
        command=["python", "-c", code],
        name=name,
        detach=True,
        working_dir="/app",
        volumes={str(folder): {"bind": "/app", "mode": "ro"}},
        user="10001:10001",
        read_only=True,
        tmpfs={"/tmp": "rw,noexec,nosuid,size=128m,uid=10001,gid=10001,mode=1777"},
        mem_limit=MEMORY_LIMIT,
        nano_cpus=int(CPU_LIMIT * 1_000_000_000),
        pids_limit=PIDS_LIMIT,
        cap_drop=["ALL"],
        security_opt=["no-new-privileges:true"],
        network_mode="bridge",
        restart_policy={"Name": "on-failure", "MaximumRetryCount": 3},
        labels={"managed-by": "telegram-python-hosting-bot", "job-id": job_id},
    )
    return container


async def deploy_job(job_id: str, folder: Path):
    set_job_status(job_id, "starting")
    try:
        container = await asyncio.to_thread(start_container, job_id, folder)
        set_job_status(job_id, "running", container.id)
        return container
    except Exception:
        log.exception("Failed to start job %s", job_id)
        set_job_status(job_id, "failed")
        raise


async def stop_job_record(job):
    if not job or not job["container_id"]:
        if job:
            set_job_status(job["job_id"], "stopped")
        return "Job container nahi mila."
    try:
        container = await asyncio.to_thread(docker_client.containers.get, job["container_id"])
        await asyncio.to_thread(container.stop, timeout=5)
        await asyncio.to_thread(container.remove, force=True)
        set_job_status(job["job_id"], "stopped")
        return "Script stop kar di gayi."
    except NotFound:
        set_job_status(job["job_id"], "stopped")
        return "Script pehle hi band thi."
    except DockerException as exc:
        return f"Docker error: {str(exc)[:300]}"


# ---------- Telegram handlers ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Python Hosting Bot\n\n"
        "Commands:\n"
        "/deploy - nayi Python script host karein\n"
        "/myjobs - apni scripts dekhein\n"
        "/stop JOB_ID - apni script band karein\n"
        "/delete JOB_ID - script aur files delete karein\n"
        "/help - help\n\n"
        "Deploy ke liye /deploy bhejein, phir .py aur requirements.txt upload karein."
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)


async def deploy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if active_count(uid) >= MAX_JOBS_PER_USER:
        await update.message.reply_text(f"Aapki active hosting limit {MAX_JOBS_PER_USER} hai.")
        return
    folder = JOBS_DIR / f"upload-{uid}-{uuid.uuid4().hex[:8]}"
    folder.mkdir(mode=0o700)
    with db() as con:
        con.execute(
            "INSERT OR REPLACE INTO pending_uploads(user_id,chat_id,folder) VALUES(?,?,?)",
            (uid, update.effective_chat.id, str(folder)),
        )
    await update.message.reply_text(
        "Ab apni Python .py file bhejein, phir requirements.txt bhejein.\n"
        "Dono files milne par hosting start hogi. requirements.txt zaroori hai; "
        "packages na hon to empty requirements.txt bhej dein."
    )


async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    pending = get_pending(uid)
    if not pending:
        await update.message.reply_text("Pehle /deploy bhejein.")
        return
    doc = update.message.document
    try:
        filename = safe_filename(doc.file_name or "")
        folder = Path(pending["folder"])
        dest = folder / filename
        await download_telegram_file(update, context, doc.file_id, dest)
        if filename == "requirements.txt":
            validate_requirements(dest)
            with db() as con:
                con.execute("UPDATE pending_uploads SET req_path=? WHERE user_id=?", (str(dest), uid))
        else:
            with db() as con:
                con.execute("UPDATE pending_uploads SET py_path=? WHERE user_id=?", (str(dest), uid))
        pending = get_pending(uid)
        if pending["py_path"] and pending["req_path"]:
            job_id = uuid.uuid4().hex[:10]
            job_folder = JOBS_DIR / job_id
            Path(pending["folder"]).rename(job_folder)
            with db() as con:
                con.execute(
                    "INSERT INTO jobs(job_id,user_id,chat_id,name,folder,status) VALUES(?,?,?,?,?,'starting')",
                    (job_id, uid, update.effective_chat.id, "main.py", str(job_folder)),
                )
                con.execute("DELETE FROM pending_uploads WHERE user_id=?", (uid,))
            await update.message.reply_text(f"Files mil gayi. Job `{job_id}` start ho rahi hai...", parse_mode="Markdown")
            try:
                container = await deploy_job(job_id, job_folder)
                await update.message.reply_text(
                    f"✅ Hosting start ho gayi!\nJob ID: `{job_id}`\nContainer: `{container.short_id}`\n"
                    "Status check: /myjobs\nStop: /stop " + job_id,
                    parse_mode="Markdown",
                )
            except Exception as exc:
                await update.message.reply_text(
                    f"❌ Script start nahi hui: {str(exc)[:500]}\n"
                    f"Job ID: {job_id}. /myjobs se status dekhein."
                )
        else:
            missing = "requirements.txt" if not pending["req_path"] else ".py file"
            await update.message.reply_text(f"File receive ho gayi. Ab {missing} upload karein.")
    except Exception as exc:
        await update.message.reply_text(f"Upload error: {str(exc)[:400]}")


async def myjobs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    jobs = user_jobs(update.effective_user.id)
    if not jobs:
        await update.message.reply_text("Aapki koi hosted script nahi hai. /deploy se shuru karein.")
        return
    lines = ["Aapki hosting jobs:"]
    for job in jobs[:30]:
        status = job["status"]
        if job["container_id"]:
            try:
                c = await asyncio.to_thread(docker_client.containers.get, job["container_id"])
                status = c.status
                set_job_status(job["job_id"], status)
            except NotFound:
                if status in ("running", "starting"):
                    status = "exited"
                    set_job_status(job["job_id"], status)
            except DockerException:
                pass
        lines.append(f"• {job['job_id']} — {status}")
    await update.message.reply_text("\n".join(lines))


async def stop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: /stop JOB_ID")
        return
    job = get_job(context.args[0])
    if not job or (job["user_id"] != update.effective_user.id and not is_admin(update.effective_user.id)):
        await update.message.reply_text("Job nahi mili ya permission nahi hai.")
        return
    result = await stop_job_record(job)
    await update.message.reply_text(result)


async def delete_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: /delete JOB_ID")
        return
    job = get_job(context.args[0])
    if not job or (job["user_id"] != update.effective_user.id and not is_admin(update.effective_user.id)):
        await update.message.reply_text("Job nahi mili ya permission nahi hai.")
        return
    if job["container_id"]:
        await stop_job_record(job)
    folder = Path(job["folder"])
    if folder.exists():
        import shutil
        await asyncio.to_thread(shutil.rmtree, folder, True)
    with db() as con:
        con.execute("DELETE FROM jobs WHERE job_id=?", (job["job_id"],))
    await update.message.reply_text("Job aur uski files delete kar di gayi.")


async def admin_users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    jobs = all_jobs()
    users = sorted({j["user_id"] for j in jobs})
    await update.message.reply_text(
        f"Users with jobs: {len(users)}\nJobs: {len(jobs)}\n"
        + ("\n".join(f"User `{u}`: {sum(1 for j in jobs if j['user_id']==u)} jobs" for u in users[:50]) or "No users"),
        parse_mode="Markdown",
    )


async def admin_jobs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    jobs = all_jobs()[:50]
    if not jobs:
        await update.message.reply_text("No jobs.")
        return
    await update.message.reply_text(
        "\n".join(f"{j['job_id']} | user {j['user_id']} | {j['status']}" for j in jobs)
    )


async def admin_stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text("Usage: /adminstop JOB_ID")
        return
    job = get_job(context.args[0])
    if not job:
        await update.message.reply_text("Job not found.")
        return
    await update.message.reply_text(await stop_job_record(job))


async def cancel_upload(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    pending = get_pending(uid)
    if not pending:
        await update.message.reply_text("Koi pending upload nahi.")
        return
    import shutil
    await asyncio.to_thread(shutil.rmtree, pending["folder"], True)
    with db() as con:
        con.execute("DELETE FROM pending_uploads WHERE user_id=?", (uid,))
    await update.message.reply_text("Upload cancel kar diya.")


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE):
    log.exception("Telegram handler error", exc_info=context.error)


def main():
    init_db()
    try:
        docker_client.ping()
    except DockerException as exc:
        raise SystemExit(f"Docker available nahi: {exc}")
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("deploy", deploy))
    app.add_handler(CommandHandler("myjobs", myjobs))
    app.add_handler(CommandHandler("stop", stop_cmd))
    app.add_handler(CommandHandler("delete", delete_cmd))
    app.add_handler(CommandHandler("cancel", cancel_upload))
    app.add_handler(CommandHandler("users", admin_users))
    app.add_handler(CommandHandler("jobs", admin_jobs))
    app.add_handler(CommandHandler("adminstop", admin_stop))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    app.add_error_handler(on_error)
    log.info("Hosting bot starting")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
