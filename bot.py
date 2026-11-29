#REHAN PRMIUIM BOT SRC

from __future__ import annotations

import asyncio
import html
import json
import logging
import os
import random
import re
import secrets
import string
import time
from datetime import datetime, timedelta

import aiosqlite
from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    Update,
)
from telegram.constants import ParseMode
from telegram.error import BadRequest, RetryAfter, TelegramError
from telegram.request import HTTPXRequest
from telegram.ext import (
    Application,
    ApplicationBuilder,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)


def _load_token() -> str:
    # 1) Prefer the environment variable (useful for hosted deployments).
    token = os.environ.get("BOT_TOKEN", "").strip()
    if token:
        return token

    # 2) Read token.txt from the same folder as this Python file.
    script_dir = os.path.dirname(os.path.abspath(__file__))
    token_file = os.path.join(script_dir, "token.txt")
    if os.path.isfile(token_file):
        try:
            with open(token_file, "r", encoding="utf-8") as f:
                token = f.read().strip()
            if token:
                return token
        except OSError as exc:
            raise RuntimeError(f"Could not read token.txt: {exc}") from exc

    # 3) Interactive Termux fallback. Save it so it is not requested next time.
    try:
        token ="9004447381:AAFiZ-STBQ0vZ8Ej7cDRQhnxsKRUmzKFTwk"
    except (EOFError, KeyboardInterrupt):
        token = ""

    if token:
        try:
            with open(token_file, "w", encoding="utf-8") as f:
                f.write(token + "\n")
            try:
                os.chmod(token_file, 0o600)
            except OSError:
                pass
            return token
        except OSError as exc:
            raise RuntimeError(
                f"Token mila, lekin token.txt save nahi hua: {exc}. "
                "BOT_TOKEN environment variable set karke run karo."
            ) from exc

    raise RuntimeError(
        "Bot token nahi mila. BOT_TOKEN environment variable set karo "
        "ya script ke folder mein token.txt banao."
    )


BOT_TOKEN = _load_token()
OWNER_ID = 8970077719
BOT_USERNAME ="@LEONx_FILES_STORE_BOT"
BOT_VERSION = "v15.0"

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "database.db")

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger(__name__)

DEFAULT_SETTINGS = {
    "bot_name": "",
    "referral_reward": "5",
    "daily_bonus": "15",
    "premium_daily_bonus_multiplier": "2",
    "premium_daily_bonus": "20",
    "support_username": "@LEON_KING01",
    "payment_username": "@LEON_KING01",
    "force_join": "1",
    "maintenance": "0",
    "star_rate": "30",
    "coin_packages": json.dumps([
        {"coins": 100, "stars": 3},
        {"coins": 500, "stars": 15},
        {"coins": 1000, "stars": 28},
        {"coins": 2500, "stars": 65},
        {"coins": 5000, "stars": 120},
    ]),
    "premium_pricing": json.dumps([
        {"days": 7, "price": 300},
        {"days": 30, "price": 900},
        {"days": 90, "price": 2200},
        {"days": 0, "price": 6000},
    ]),
    "coin_rate_ind": "5",
    "ind_payment_details": "Phone Pe (Send Money): 01XXXXXXXXX\nUPI (Send Money): 01XXXXXXXXX",
    "spin_settings": json.dumps({
        "chance_coins_low": 50,
        "chance_coins_high": 25,
        "chance_file": 10,
        "chance_premium": 15,
        "coins_low_min": 20,
        "coins_low_max": 140,
        "coins_high_min": 150,
        "coins_high_max": 300,
        "premium_days": 7,
    }),
    "mystery_box_pricing": json.dumps([
        {"tier": "random", "label": "💫 Random File", "price": 100},
        {"tier": "rare", "label": "💎 Rare File", "price": 500},
        {"tier": "premium", "label": "👑 Premium Project", "price": 1000},
    ]),
    "referral_milestones": json.dumps([
        {"count": 5, "reward": 100},
        {"count": 10, "reward": 250},
        {"count": 25, "reward": 700},
        {"count": 50, "reward": 1500},
    ]),
    "streak_rewards": json.dumps([
        {"days": 3, "reward": 30},
        {"days": 7, "reward": 100},
        {"days": 14, "reward": 250},
        {"days": 30, "reward": 600},
    ]),
}

FILE_TYPE_ICON = {
    "document": "📄", "video": "🎬", "audio": "🎵", "photo": "🖼",
    "voice": "🎙", "animation": "🎞", "video_note": "🎥",
}

USE_CUSTOM_EMOJI = False
CUSTOM_EMOJI: dict[str, str] = {
}

DIVIDER = "───────────────────"


_db_lock = asyncio.Lock()


DUPLICATE_COOLDOWN_SECONDS = 0.6
FLOOD_WINDOW_SECONDS = 3.0
FLOOD_MAX_ACTIONS = 12

_last_action_by_key: dict[tuple[int, str], float] = {}
_recent_action_times: dict[int, list[float]] = {}

_user_action_locks: dict[int, asyncio.Lock] = {}
_user_action_locks_guard = asyncio.Lock()


async def get_user_action_lock(user_id: int) -> asyncio.Lock:
    async with _user_action_locks_guard:
        lock = _user_action_locks.get(user_id)
        if lock is None:
            lock = asyncio.Lock()
            _user_action_locks[user_id] = lock
        return lock


async def group_restriction_guard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if chat is None or chat.type == "private":
        return

    if update.callback_query:
        is_bot_trigger = True
    else:
        msg = update.message
        if msg is None or not msg.text:
            return
        is_bot_trigger = msg.text.startswith("/") or msg.text in TEXT_ROUTES

    if not is_bot_trigger:
        return

    try:
        await update.effective_message.reply_text("📩 Please Use this bot in Bot DM.")
    except TelegramError:
        pass
    raise ApplicationHandlerStop


async def flood_guard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if user is None:
        return

    if update.callback_query:
        action_id = update.callback_query.data or ""
    elif update.message and update.message.text:
        action_id = update.message.text
    else:
        return

    now = time.monotonic()

    key = (user.id, action_id)
    last_same = _last_action_by_key.get(key, 0.0)
    _last_action_by_key[key] = now
    if now - last_same < DUPLICATE_COOLDOWN_SECONDS:
        if update.callback_query:
            try:
                await update.callback_query.answer()
            except TelegramError:
                pass
        raise ApplicationHandlerStop

    history = _recent_action_times.setdefault(user.id, [])
    history[:] = [t for t in history if now - t < FLOOD_WINDOW_SECONDS]
    history.append(now)
    if len(history) > FLOOD_MAX_ACTIONS:
        if update.callback_query:
            try:
                await update.callback_query.answer("⏳ Please slow down a little.", show_alert=False)
            except TelegramError:
                pass
        raise ApplicationHandlerStop


class RateLimiter:
    def __init__(self, rate: float):
        self.interval = 1.0 / rate
        self._lock = asyncio.Lock()
        self._next_time = time.monotonic()

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            wait = self._next_time - now
            if wait > 0:
                await asyncio.sleep(wait)
                now = time.monotonic()
            self._next_time = now + self.interval


TELEGRAM_SEND_LIMITER = RateLimiter(25)

DB_POOL_SIZE = int(os.environ.get("DB_POOL_SIZE", "64"))
_db_pool: "asyncio.Queue[aiosqlite.Connection]" = None


async def init_db_pool() -> None:
    global _db_pool
    _db_pool = asyncio.Queue(maxsize=DB_POOL_SIZE)
    for _ in range(DB_POOL_SIZE):
        conn = await aiosqlite.connect(DB_PATH)
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA journal_mode = WAL;")
        await conn.execute("PRAGMA synchronous = NORMAL;")
        await conn.execute("PRAGMA busy_timeout = 8000;")
        await conn.execute("PRAGMA foreign_keys = ON;")
        await _db_pool.put(conn)
    log.info("DB connection pool ready (%d connections)", DB_POOL_SIZE)


async def close_db_pool() -> None:
    if _db_pool is None:
        return
    while not _db_pool.empty():
        conn = await _db_pool.get()
        await conn.close()


class _PooledConnection:
    """Async context manager — borrows a connection from the shared pool
    instead of opening a new one. Drop-in replacement for
    `aiosqlite.connect(DB_PATH)` at every call site."""

    async def __aenter__(self) -> aiosqlite.Connection:
        self.conn = await _db_pool.get()
        return self.conn

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await _db_pool.put(self.conn)


def db_conn() -> _PooledConnection:
    return _PooledConnection()


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                join_date TEXT,
                is_banned INTEGER DEFAULT 0,
                referred_by INTEGER,
                last_bonus_time TEXT,
                last_seen TEXT
            );

            CREATE TABLE IF NOT EXISTS files (
                file_pk INTEGER PRIMARY KEY AUTOINCREMENT,
                tg_file_id TEXT NOT NULL,
                tg_file_unique_id TEXT,
                file_kind TEXT NOT NULL,
                file_name TEXT NOT NULL,
                file_size INTEGER DEFAULT 0,
                description TEXT DEFAULT '',
                price INTEGER DEFAULT 0,
                upload_date TEXT,
                downloads_count INTEGER DEFAULT 0,
                uploaded_by INTEGER,
                premium_only INTEGER DEFAULT 0,
                is_deleted INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS wallet (
                user_id INTEGER PRIMARY KEY,
                coins INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS transactions (
                tx_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                tx_type TEXT,
                amount INTEGER,
                description TEXT,
                timestamp TEXT
            );

            CREATE TABLE IF NOT EXISTS payments (
                payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                stars INTEGER,
                coins INTEGER,
                screenshot_file_id TEXT,
                status TEXT DEFAULT 'pending',
                admin_id INTEGER,
                reason TEXT,
                timestamp TEXT,
                payment_method TEXT DEFAULT 'stars',
                amount_ind INTEGER
            );

            CREATE TABLE IF NOT EXISTS redeems (
                code TEXT PRIMARY KEY,
                coin_reward INTEGER DEFAULT 0,
                premium_days INTEGER DEFAULT 0,
                usage_limit INTEGER DEFAULT 0,
                used_count INTEGER DEFAULT 0,
                expiry_date TEXT,
                status TEXT DEFAULT 'active',
                created_by INTEGER,
                created_at TEXT
            );

            CREATE TABLE IF NOT EXISTS redeem_uses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT,
                user_id INTEGER,
                timestamp TEXT,
                UNIQUE(code, user_id)
            );

            CREATE TABLE IF NOT EXISTS referrals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                referrer_id INTEGER,
                new_user_id INTEGER UNIQUE,
                date TEXT,
                reward INTEGER
            );

            CREATE TABLE IF NOT EXISTS force_channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE,
                chat_id INTEGER,
                title TEXT,
                invite_link TEXT,
                chat_type TEXT,
                added_date TEXT
            );

            CREATE TABLE IF NOT EXISTS admins (
                user_id INTEGER PRIMARY KEY,
                added_date TEXT
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );

            CREATE TABLE IF NOT EXISTS downloads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                file_pk INTEGER,
                timestamp TEXT
            );

            CREATE TABLE IF NOT EXISTS premium (
                user_id INTEGER PRIMARY KEY,
                expiry_date TEXT,
                is_lifetime INTEGER DEFAULT 0,
                granted_by INTEGER,
                granted_at TEXT
            );

            CREATE TABLE IF NOT EXISTS purchases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                file_pk INTEGER,
                price INTEGER,
                timestamp TEXT
            );

            CREATE TABLE IF NOT EXISTS tickets (
                ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                subject TEXT,
                body TEXT,
                status TEXT DEFAULT 'open',
                admin_id INTEGER,
                created_at TEXT,
                closed_at TEXT
            );

            CREATE TABLE IF NOT EXISTS admin_logs (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_id INTEGER,
                action_text TEXT,
                timestamp TEXT
            );

            CREATE TABLE IF NOT EXISTS file_requests (
                request_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                request_text TEXT,
                status TEXT DEFAULT 'open',
                timestamp TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_files_deleted ON files(is_deleted);
            CREATE INDEX IF NOT EXISTS idx_tx_user ON transactions(user_id);
            CREATE INDEX IF NOT EXISTS idx_purchases_user_file ON purchases(user_id, file_pk);
            CREATE INDEX IF NOT EXISTS idx_downloads_user ON downloads(user_id);
            """
        )
        await db.commit()

        migrations = [
            ("files", "premium_only", "INTEGER DEFAULT 0"),
            ("payments", "payment_method", "TEXT DEFAULT 'stars'"),
            ("payments", "amount_ind", "INTEGER"),
            ("redeems", "source", "TEXT DEFAULT 'admin'"),
            ("admins", "role", "TEXT DEFAULT 'junior'"),
            ("users", "login_streak", "INTEGER DEFAULT 0"),
            ("users", "last_login_date", "TEXT"),
            ("users", "referral_milestone_reached", "INTEGER DEFAULT 0"),
            ("force_channels", "chat_type", "TEXT"),
            ("force_channels", "invite_link", "TEXT"),
            ("users", "spin_count_today", "INTEGER DEFAULT 0"),
            ("users", "spin_reset_date", "TEXT"),
            ("files", "mystery_tier", "TEXT"),
            ("files", "featured", "INTEGER DEFAULT 0"),
        ]
        for table, column, coltype in migrations:
            try:
                await db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {coltype}")
                await db.commit()
                log.info("Migrated: added %s.%s", table, column)
            except aiosqlite.OperationalError:
                pass

        for k, v in DEFAULT_SETTINGS.items():
            await db.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v)
            )
        await db.execute(
            "INSERT OR IGNORE INTO admins (user_id, added_date) VALUES (?, ?)",
            (OWNER_ID, datetime.utcnow().isoformat()),
        )
        await db.commit()
    log.info("Database ready at %s", DB_PATH)



async def get_setting(key: str, default: str = "") -> str:
    async with db_conn() as db:
        cur = await db.execute("SELECT value FROM settings WHERE key=?", (key,))
        row = await cur.fetchone()
        return row[0] if row else default


async def set_setting(key: str, value: str) -> None:
    async with db_conn() as db:
        await db.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        await db.commit()



async def ensure_user(user_id: int, username: str | None, first_name: str | None,
                       referred_by: int | None = None) -> bool:
    """Returns True if this is a newly created user."""
    async with db_conn() as db:
        cur = await db.execute("SELECT user_id FROM users WHERE user_id=?", (user_id,))
        exists = await cur.fetchone()
        now = datetime.utcnow().isoformat()
        if exists:
            await db.execute(
                "UPDATE users SET username=?, first_name=?, last_seen=? WHERE user_id=?",
                (username, first_name, now, user_id),
            )
            await db.commit()
            return False
        await db.execute(
            "INSERT INTO users (user_id, username, first_name, join_date, referred_by, last_seen) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, username, first_name, now, referred_by, now),
        )
        await db.execute(
            "INSERT OR IGNORE INTO wallet (user_id, coins) VALUES (?, 0)", (user_id,)
        )
        await db.commit()
        return True


async def is_admin(user_id: int) -> bool:
    if user_id == OWNER_ID:
        return True
    async with db_conn() as db:
        cur = await db.execute("SELECT 1 FROM admins WHERE user_id=?", (user_id,))
        return (await cur.fetchone()) is not None


async def is_banned(user_id: int) -> bool:
    async with db_conn() as db:
        cur = await db.execute("SELECT is_banned FROM users WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
        return bool(row and row[0])


async def get_user_row(user_id: int):
    async with db_conn() as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
        return await cur.fetchone()



async def get_balance(user_id: int) -> int:
    async with db_conn() as db:
        cur = await db.execute("SELECT coins FROM wallet WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
        if row is None:
            await db.execute("INSERT OR IGNORE INTO wallet (user_id, coins) VALUES (?, 0)", (user_id,))
            await db.commit()
            return 0
        return row[0]


async def add_coins(user_id: int, amount: int, tx_type: str, description: str = "") -> int:
    async with _db_lock:
        async with db_conn() as db:
            await db.execute(
                "INSERT INTO wallet (user_id, coins) VALUES (?, 0) "
                "ON CONFLICT(user_id) DO NOTHING", (user_id,)
            )
            await db.execute(
                "UPDATE wallet SET coins = coins + ? WHERE user_id=?", (amount, user_id)
            )
            await db.execute(
                "INSERT INTO transactions (user_id, tx_type, amount, description, timestamp) "
                "VALUES (?, ?, ?, ?, ?)",
                (user_id, tx_type, amount, description, datetime.utcnow().isoformat()),
            )
            await db.commit()
            cur = await db.execute("SELECT coins FROM wallet WHERE user_id=?", (user_id,))
            row = await cur.fetchone()
            return row[0]


async def remove_coins(user_id: int, amount: int, tx_type: str, description: str = "") -> bool:
    """Returns False if insufficient b
