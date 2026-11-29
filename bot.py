[K]
# ============================================================
#  PREMIUM STORE — Single-file bot + admin panel
#  Stack: aiogram 3 + FastAPI + SQLite + Tailwind
#  Payment: Manual UPI (PayU ID) — admin approves screenshot
#  Keys: NEXON-XXXX-XXXX-XXXX
# ============================================================

import asyncio
import os
import sqlite3
import string
import secrets as pysecrets
import time
from typing import Optional

# ---------- Telegram ----------
from aiogram import Bot, Dispatcher, F
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
)
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

# ---------- Web ----------
from fastapi import FastAPI, Request, Form, Depends, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.templating import Jinja2Templates
import uvicorn

# ============================================================
#  CONFIG
# ============================================================
BOT_TOKEN = os.getenv("9299848557:AAHbF6yUDiCW6UzHMfzMkqUgikFQLatF79Q", "").strip()
ADMIN_IDS = [
    int(item.strip())
    for item in os.getenv("ADMIN_IDS", "8970077719").split(",")
    if item.strip().isdigit()
]
UPI_ID = os.getenv("UPI_ID", "babita.8743@ptaxis")
UPI_NAME = os.getenv("UPI_NAME", "Premium Store")
SUPPORT_CONTACT = os.getenv("SUPPORT_CONTACT", "@LEON_KING01")

PLANS = {
    "1m":  {"label": "1 Month Premium",   "price": 149,  "days": 30},
    "3m":  {"label": "3 Months Premium",  "price": 399,  "days": 90},
    "12m": {"label": "12 Months Premium", "price": 1199, "days": 365},
}

KEY_PREFIX     = "NEXON"
DB_PATH        = "store.db"
SHOTS_DIR      = "shots"
ADMIN_HOST = os.getenv("HOST", "0.0.0.0")
ADMIN_PORT = int(os.getenv("PORT", "8000"))
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")

os.makedirs(SHOTS_DIR, exist_ok=True)

# ============================================================
#  DATABASE
# ============================================================
def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            tg_id INTEGER PRIMARY KEY,
            username TEXT,
            joined INTEGER
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tg_id INTEGER,
            plan TEXT,
            price INTEGER,
            screenshot TEXT,
            status TEXT DEFAULT 'pending',
            created INTEGER,
            note TEXT
        );
        CREATE TABLE IF NOT EXISTS keys (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key TEXT UNIQUE,
            plan TEXT,
            days INTEGER,
            issued_to INTEGER,
            order_id INTEGER,
            issued INTEGER,
            expires INTEGER,
            revoked INTEGER DEFAULT 0
        );
        """)

def db_add_user(tg_id, username):
    with conn() as c:
        c.execute("INSERT OR IGNORE INTO users(tg_id,username,joined) VALUES(?,?,?)",
                  (tg_id, username, int(time.time())))

def db_create_order(tg_id, plan, price, screenshot):
    with conn() as c:
        cur = c.execute(
            "INSERT INTO orders(tg_id,plan,price,screenshot,created) VALUES(?,?,?,?,?)",
            (tg_id, plan, price, screenshot, int(time.time())))
        return cur.lastrowid

def db_get_order(oid):
    with conn() as c:
        return c.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()

def db_list_orders(status: Optional[str] = None):
    with conn() as c:
        if status:
            return c.execute("SELECT * FROM orders WHERE status=? ORDER BY id DESC", (status,)).fetchall()
        return c.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 200").fetchall()

def db_update_order(oid, status, note=None):
    with conn() as c:
        c.execute("UPDATE orders SET status=?, note=? WHERE id=?", (status, note, oid))

def db_insert_key(key, plan, days, issued_to, order_id):
    now = int(time.time())
    exp = now + days * 86400
    with conn() as c:
        c.execute("""INSERT INTO keys(key,plan,days,issued_to,order_id,issued,expires)
                     VALUES(?,?,?,?,?,?,?)""",
                  (key, plan, days, issued_to, order_id, now, exp))

def db_list_keys():
    with conn() as c:
        return c.execute("SELECT * FROM keys ORDER BY id DESC LIMIT 300").fetchall()

def db_revoke_key(kid):
    with conn() as c:
        c.execute("UPDATE keys SET revoked=1 WHERE id=?", (kid,))

def db_stats():
    with conn() as c:
        p   = c.execute("SELECT COUNT(*) FROM orders WHERE status='pending'").fetchone()[0]
        a   = c.execute("SELECT COUNT(*) FROM orders WHERE status='approved'").fetchone()[0]
        r   = c.execute("SELECT COUNT(*) FROM orders WHERE status='rejected'").fetchone()[0]
        rev = c.execute("SELECT COALESCE(SUM(price),0) FROM orders WHERE status='approved'").fetchone()[0]
        return {"pending": p, "approved": a, "rejected": r, "revenue": rev}

# ============================================================
#  KEY GENERATOR
# ============================================================
_ALPHABET = string.ascii_uppercase + string.digits

def _block(n=4):
    return "".join(pysecrets.choice(_ALPHABET) for _ in range(n))

def new_key():
    return f"{KEY_PREFIX}-{_block()}-{_block()}-{_block()}"

# ============================================================
#  TELEGRAM BOT
# ============================================================
bot = Bot(BOT_TOKEN)
dp  = Dispatcher()

class Flow(StatesGroup):
    waiting_screenshot = State()

def main_menu():
    kb = []
    for code, p in PLANS.items():
        kb.append([InlineKeyboardButton(
            text=f"{p['label']} — ₹{p['price']}",
            callback_data=f"plan:{code}")])
    kb.append([InlineKeyboardButton(
        text="📞 Support",
        url=f"https://t.me/{SUPPORT_CONTACT.lstrip('@')}")])
    return InlineKeyboardMarkup(inline_keyboard=kb)

@dp.message(CommandStart())
async def cmd_start(m: Message):
    db_add_user(m.from_user.id, m.from_user.username or "")
    await m.answer(
        "👋 Welcome to <b>Premium Store</b>\n\n"
        "Pick a plan below to get your access key instantly after payment verification.",
        reply_markup=main_menu(), parse_mode="HTML")

@dp.callback_query(F.data.startswith("plan:"))
async def pick_plan(cb: CallbackQuery, state: FSMContext):
    code = cb.data.split(":")[1]
    p = PLANS[code]
    await state.update_data(plan=code)
    await state.set_state(Flow.waiting_screenshot)
    await cb.message.edit_text(
        f"🧾 <b>{p['label']}</b>\n"
        f"Amount: <b>₹{p['price']}</b>\n\n"
        f"Pay to UPI:\n<code>{UPI_ID}</code>\nName: {UPI_NAME}\n\n"
        f"After paying, <b>send the payment screenshot here</b> as a photo.",
        parse_mode="HTML")

@dp.message(Flow.waiting_screenshot, F.photo)
async def got_shot(m: Message, state: FSMContext):
    data = await state.get_data()
    plan = data.get("plan")
    p = PLANS[plan]
    file = await bot.get_file(m.photo[-1].file_id)
    path = f"{SHOTS_DIR}/{m.from_user.id}_{int(time.time())}.jpg"
    await bot.download_file(file.file_path, path)

    oid = db_create_order(m.from_user.id, plan, p["price"], path)
    await state.clear()

    await m.answer("✅ Screenshot received. Awaiting admin verification — you'll get your key here shortly.")

    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Approve", callback_data=f"ap:{oid}"),
        InlineKeyboardButton(text="❌ Reject",  callback_data=f"rj:{oid}"),
    ]])
    for admin in ADMIN_IDS:
        try:
            await bot.send_photo(
                admin, FSInputFile(path),
                caption=(f"🆕 Order #{oid}\n"
                         f"User: <code>{m.from_user.id}</code> (@{m.from_user.username})\n"
                         f"Plan: {p['label']} — ₹{p['price']}"),
                reply_markup=kb, parse_mode="HTML")
        except Exception as e:
            print("admin notify fail:", e)

@dp.message(Flow.waiting_screenshot)
async def need_photo(m: Message):
    await m.answer("Please send a <b>photo</b> of your payment screenshot.", parse_mode="HTML")

async def deliver(order_id: int, approve: bool = True):
    o = db_get_order(order_id)
    if not o or o["status"] != "pending":
        return
    if not approve:
        db_update_order(order_id, "rejected", "Payment not verified")
        try:
            await bot.send_message(o["tg_id"],
                "❌ Your payment could not be verified. Contact support.")
        except Exception:
            pass
        return
    p = PLANS[o["plan"]]
    key = new_key()
    db_insert_key(key, o["plan"], p["days"], o["tg_id"], order_id)
    db_update_order(order_id, "approved", key)
    await bot.send_message(
        o["tg_id"],
        f"🎉 <b>Payment verified!</b>\n\n"
        f"Your key:\n<code>{key}</code>\n\n"
        f"Plan: {p['label']} ({p['days']} days)\n"
        f"Redeem it in the premium portal. Enjoy!",
        parse_mode="HTML")

@dp.callback_query(F.data.startswith(("ap:", "rj:")))
async def admin_action(cb: CallbackQuery):
    if cb.from_user.id not in ADMIN_IDS:
        return await cb.answer("Not allowed", show_alert=True)
    act, oid = cb.data.split(":")
    await deliver(int(oid), approve=(act == "ap"))
    try:
        await cb.message.edit_caption(
            caption=(cb.message.caption or "") +
                    f"\n\n— {'✅ Approved' if act == 'ap' else '❌ Rejected'}")
    except Exception:
        pass
    await cb.answer("Done")

# ============================================================
#  ADMIN WEB PANEL
# ============================================================
app = FastAPI(title="Premium Admin")
security = HTTPBasic()

ADMIN_HTML = r"""
<!doctype html>
<html lang="en" class="dark">
<head>
<meta charset="utf-8">
<title>Premium Admin</title>
<script src="https://cdn.tailwindcss.com"></script>
<script>tailwind.config = { darkMode: 'class' }</script>
</head>
<body class="bg-black text-zinc-100 min-h-screen">

<header class="border-b border-zinc-800 bg-zinc-950/80 backdrop-blur sticky top-0 z-10">
  <div class="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
    <div class="flex items-center gap-3">
      <div class="w-9 h-9 rounded-xl bg-gradient-to-br from-indigo-500 to-fuchsia-500"></div>
      <div>
        <h1 class="font-semibold text-lg">Premium Admin</h1>
        <p class="text-xs text-zinc-500">Manual payment verification</p>
      </div>
    </div>
    <div class="text-xs text-zinc-500">Nexon keys · PayU UPI</div>
  </div>
</header>

<main class="max-w-7xl mx-auto px-6 py-8 space-y-8">

  <section class="grid grid-cols-2 md:grid-cols-4 gap-4">
    <div class="bg-zinc-900 border border-zinc-800 rounded-2xl p-5">
      <p class="text-xs text-zinc-500 uppercase">Pending</p>
      <p class="text-3xl font-bold text-amber-400 mt-1">{{ stats.pending }}</p>
    </div>
    <div class="bg-zinc-900 border border-zinc-800 rounded-2xl p-5">
      <p class="text-xs text-zinc-500 uppercase">Approved</p>
      <p class="text-3xl font-bold text-emerald-400 mt-1">{{ stats.approved }}</p>
    </div>
    <div class="bg-zinc-900 border border-zinc-800 rounded-2xl p-5">
      <p class="text-xs text-zinc-500 uppercase">Rejected</p>
      <p class="text-3xl font-bold text-rose-400 mt-1">{{ stats.rejected }}</p>
    </div>
    <div class="bg-zinc-900 border border-zinc-800 rounded-2xl p-5">
      <p class="text-xs text-zinc-500 uppercase">Revenue</p>
      <p class="text-3xl font-bold text-indigo-400 mt-1">₹{{ stats.revenue }}</p>
    </div>
  </section>

  <section class="bg-zinc-900 border border-zinc-800 rounded-2xl p-6">
    <h2 class="font-semibold mb-4">Generate Keys</h2>
    <form action="/genkey" method="post" class="flex flex-wrap gap-3 items-end">
      <div>
        <label class="text-xs text-zinc-500 block mb-1">Plan</label>
        <select name="plan" class="bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm">
          {% for code, p in plans.items() %}
          <option value="{{ code }}">{{ p.label }}</option>
          {% endfor %}
        </select>
      </div>
      <div>
        <label class="text-xs text-zinc-500 block mb-1">Count</label>
        <input type="number" name="count" value="1" min="1" max="50"
               class="bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-2 text-sm w-24">
      </div>
      <button class="bg-indigo-600 hover:bg-indigo-500 transition px-4 py-2 rounded-lg text-sm font-medium">
        Generate
      </button>
    </form>
  </section>

  <section class="bg-zinc-900 border border-zinc-800 rounded-2xl overflow-hidden">
    <div class="px-6 py-4 border-b border-zinc-800 flex items-center justify-between">
      <h2 class="font-semibold">Orders</h2>
      <span class="text-xs text-zinc-500">Latest 200</span>
    </div>
    <div class="overflow-x-auto">
      <table class="w-full text-sm">
        <thead class="bg-zinc-950/50 text-zinc-500 text-xs uppercase">
          <tr>
            <th class="text-left px-6 py-3">#</th>
            <th class="text-left px-6 py-3">User</th>
            <th class="text-left px-6 py-3">Plan</th>
            <th class="text-left px-6 py-3">Amount</th>
            <th class="text-left px-6 py-3">Status</th>
            <th class="text-left px-6 py-3">Key</th>
            <th class="text-right px-6 py-3">Actions</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-zinc-800">
          {% for o in orders %}
          <tr class="hover:bg-zinc-800/30">
            <td class="px-6 py-4 text-zinc-500">#{{ o.id }}</td>
            <td class="px-6 py-4"><code class="text-xs">{{ o.tg_id }}</code></td>
            <td class="px-6 py-4">{{ plans[o.plan].label }}</td>
            <td class="px-6 py-4">₹{{ o.price }}</td>
            <td class="px-6 py-4">
              {% if o.status == 'pending' %}
                <span class="px-2 py-1 rounded-full bg-amber-500/10 text-amber-400 text-xs">pending</span>
              {% elif o.status == 'approved' %}
                <span class="px-2 py-1 rounded-full bg-emerald-500/10 text-emerald-400 text-xs">approved</span>
              {% else %}
                <span class="px-2 py-1 rounded-full bg-rose-500/10 text-rose-400 text-xs">rejected</span>
              {% endif %}
            </td>
            <td class="px-6 py-4"><code class="text-xs text-indigo-300">{{ o.note or '—' }}</code></td>
            <td class="px-6 py-4 text-right space-x-2">
              {% if o.status == 'pending' %}
              <form action="/approve/{{ o.id }}" method="post" class="inline">
                <button class="bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 rounded-lg text-xs font-medium">Approve</button>
              </form>
              <form action="/reject/{{ o.id }}" method="post" class="inline">
                <button class="bg-rose-600 hover:bg-rose-500 px-3 py-1.5 rounded-lg text-xs font-medium">Reject</button>
              </form>
              {% else %}
              <span class="text-zinc-600 text-xs">—</span>
              {% endif %}
            </td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
  </section>

  <section class="bg-zinc-900 border border-zinc-800 rounded-2xl overflow-hidden">
    <div class="px-6 py-4 border-b border-zinc-800">
      <h2 class="font-semibold">Issued Keys</h2>
    </div>
    <div class="overflow-x-auto">
      <table class="w-full text-sm">
        <thead class="bg-zinc-950/50 text-zinc-500 text-xs uppercase">
          <tr>
            <th class="text-left px-6 py-3">Key</th>
            <th class="text-left px-6 py-3">Plan</th>
            <th class="text-left px-6 py-3">Issued To</th>
            <th class="text-left px-6 py-3">Expires</th>
            <th class="text-left px-6 py-3">Status</th>
            <th class="text-right px-6 py-3">Action</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-zinc-800">
          {% for k in keys %}
          <tr class="hover:bg-zinc-800/30">
            <td class="px-6 py-4"><code class="text-xs text-indigo-300">{{ k.key }}</code></td>
            <td class="px-6 py-4">{{ plans[k.plan].label }}</td>
            <td class="px-6 py-4"><code class="text-xs">{{ k.issued_to or 'unassigned' }}</code></td>
            <td class="px-6 py-4 text-zinc-400 text-xs">{{ k.expires }}</td>
            <td class="px-6 py-4">
              {% if k.revoked %}
                <span class="px-2 py-1 rounded-full bg-rose-500/10 text-rose-400 text-xs">revoked</span>
              {% else %}
                <span class="px-2 py-1 rounded-full bg-emerald-500/10 text-emerald-400 text-xs">active</span>
              {% endif %}
            </td>
            <td class="px-6 py-4 text-right">
              {% if not k.revoked %}
              <form action="/revoke/{{ k.id }}" method="post" class="inline">
                <button class="bg-zinc-700 hover:bg-zinc-600 px-3 py-1.5 rounded-lg text-xs">Revoke</button>
              </form>
              {% endif %}
            </td>
          </tr>
          {% endfor %}
        </tbody>
      </table>
    </div>
  </section>

</main>
</body>
</html>
"""

def auth(c: HTTPBasicCredentials = Depends(security)):
    if not pysecrets.compare_digest(c.password, ADMIN_PASSWORD):
        raise HTTPException(401, "Unauthorized")
    return True

@app.get("/", response_class=HTMLResponse)
def home(request: Request, _=Depends(auth)):
    html = ADMIN_HTML
    # tiny template pass-through without Jinja2Templates file
    from jinja2 import Template
    tpl = Template(html)
    return HTMLResponse(tpl.render(
        orders=db_list_orders(),
        keys=db_list_keys(),
        stats=db_stats(),
        plans=PLANS,
    ))

@app.post("/approve/{oid}")
def approve(oid: int, _=Depends(auth)):
    o = db_get_order(oid)
    if o and o["status"] == "pending":
        p = PLANS[o["plan"]]
        key = new_key()
        db_insert_key(key, o["plan"], p["days"], o["tg_id"], oid)
        db_update_order(oid, "approved", key)
    return RedirectResponse("/", status_code=303)

@app.post("/reject/{oid}")
def reject(oid: int, _=Depends(auth)):
    db_update_order(oid, "rejected", "Rejected by admin")
    return RedirectResponse("/", status_code=303)

@app.post("/genkey")
def genkey(plan: str = Form(...), count: int = Form(1), _=Depends(auth)):
    p = PLANS[plan]
    for _i in range(count):
        db_insert_key(new_key(), plan, p["days"], 0, 0)
    return RedirectResponse("/", status_code=303)

@app.post("/revoke/{kid}")
def revoke(kid: int, _=Depends(auth)):
    db_revoke_key(kid)
    return RedirectResponse("/", status_code=303)

# ============================================================
#  LAUNCH BOTH
# ============================================================
async def run_bot():
    print("🤖 Bot polling...")
    await dp.start_polling(bot)

def run_admin():
    print(f"🌐 Admin on http://{ADMIN_HOST}:{ADMIN_PORT}")
    uvicorn.run(app, host=ADMIN_HOST, port=ADMIN_PORT, log_level="warning")

async def main():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN environment variable is missing.")
    if not ADMIN_IDS:
        raise RuntimeError("Set at least one numeric Telegram ID in ADMIN_IDS.")
    if not ADMIN_PASSWORD:
        raise RuntimeError("Set a strong ADMIN_PASSWORD environment variable.")
    init_db()
    await asyncio.gather(
        run_bot(),
        asyncio.to_thread(run_admin),
    )

if __name__ == "__main__":
    asyncio.run(main())
