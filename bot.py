# ===== REHAN HOSTING BOT - SAB KUCH EK HI FILE ME =====
# Bas isko copy karke main.py me paste kar de, ho gaya!

import telebot
import json
import os
import requests
import threading
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton

# ===== YAHI 2 CHEEZ DAAL - BAAKI SAB BHARA HUA HAI =====
TOKEN = "8608134799:AAEa_Rd52-bhVAUH_aqFdCaLqFcAYXIbcF4"
OWNER_ID = 8500646695 # @userinfobot se teri ID daal de
# =====================================================

CHANNEL = "@Wibes_Mods_X_REHAN"
UPDATE_LINK = "https://t.me/Wibes_Mods_X_REHAN"
SUPPORT_LINK = "https://t.me/REHAN_X_MODS_BOT"

bot = telebot.TeleBot(TOKEN)
OWNER_LIMIT = 15
NORMAL_LIMIT = 3
PREMIUM_LIMIT = 10

if not os.path.exists("data.json"):
    json.dump({"users": {}, "premium": [], "banned": [], "admins": []}, open("data.json","w"))
def load(): return json.load(open("data.json"))
def save(d): json.dump(d, open("data.json","w"), indent=2)

def is_owner(uid): return uid == OWNER_ID
def is_admin(uid):
    d = load()
    return uid == OWNER_ID or str(uid) in d.get("admins", [])
def is_joined(uid):
    try:
        m = bot.get_chat_member(CHANNEL, uid)
        return m.status in ["member", "administrator", "creator"]
    except: return False
def is_banned(uid): return str(uid) in load().get("banned", [])
def get_limit(uid):
    d = load()
    if uid == OWNER_ID: return OWNER_LIMIT
    if str(uid) in d.get("premium", []): return PREMIUM_LIMIT
    return NORMAL_LIMIT
def my_bots(uid): return load()["users"].get(str(uid), [])

# ===== YE WO BOT HAI JO HOST HOGA - ISKO ALAG FILE NAHI CHAHIYE, YAHI HAI =====
def run_hosted_bot(token):
    try:
        hb = telebot.TeleBot(token)
        @hb.message_handler(commands=['start'])
        def hs(m):
            hb.reply_to(m, "Me host ho gaya! 🔥 REHAN HOSTING se chal raha hu.")
        @hb.message_handler(func=lambda m: True)
        def hall(m):
            hb.reply_to(m, f"Tu bola: {m.text}")
        print(f"Hosted Bot ON: {token[:10]}...")
        hb.infinity_polling()
    except Exception as e:
        print(f"Hosted Bot Band: {e}")

def start_all_saved_bots():
    d = load()
    for uid, tokens in d["users"].items():
        for t in tokens:
            threading.Thread(target=run_hosted_bot, args=(t,), daemon=True).start()

# ===== BUTTONS =====
def main_menu(uid):
    kb = InlineKeyboardMarkup(row_width=2)
    kb.add(
        InlineKeyboardButton("📤 Upload File / Host Bot", callback_data="upload"),
        InlineKeyboardButton("📁 Manage My Bots", callback_data="manage"),
    )
    kb.add(
        InlineKeyboardButton("📢 Update Channel", url=UPDATE_LINK),
        InlineKeyboardButton("📩 Support", url=SUPPORT_LINK),
    )
    if is_admin(uid):
        kb.add(InlineKeyboardButton("👑 Admin Panel", callback_data="admin_panel"))
    if is_owner(uid):
        kb.add(InlineKeyboardButton("🔥 Owner Panel", callback_data="owner_panel"))
    return kb

def join_kb():
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("📢 Channel Join Karo", url=UPDATE_LINK))
    kb.add(InlineKeyboardButton("✅ Join Kar Liya", callback_data="check_join"))
    return kb

def admin_kb():
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("👥 All Users / Stats", callback_data="admin_users"))
    kb.add(InlineKeyboardButton("🚫 Ban User - /ban ID", callback_data="admin_ban_info"))
    kb.add(InlineKeyboardButton("✅ Unban User - /unban ID", callback_data="admin_unban_info"))
    kb.add(InlineKeyboardButton("⬅️ Back", callback_data="back_home"))
    return kb

def owner_kb():
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("⭐ Add Premium - /addpremium ID", callback_data="owner_prem_info"))
    kb.add(InlineKeyboardButton("❌ Remove Premium", callback_data="owner_remprem_info"))
    kb.add(InlineKeyboardButton("👤 Add Admin - /addadmin ID", callback_data="owner_addadmin_info"))
    kb.add(InlineKeyboardButton("📊 Total Stats", callback_data="admin_users"))
    kb.add(InlineKeyboardButton("⬅️ Back", callback_data="back_home"))
    return kb

@bot.message_handler(commands=['start'])
def start(m):
    uid = m.from_user.id
    if is_banned(uid):
        bot.send_message(m.chat.id, "Tu ELIMINATED hai ❌", reply_markup=main_menu(uid))
        return
    if not is_joined(uid):
        bot.send_message(m.chat.id, "Pehle Channel Join Karo bhai! 👇", reply_markup=join_kb())
        return
    limit = get_limit(uid)
    mine = len(my_bots(uid))
    bot.send_message(m.chat.id, f"🔥 REHAN HOSTING BOT\n\nTera Slot: {mine}/{limit}\n\nNeeche se button daba, likhna kuch nahi hai 👇", reply_markup=main_menu(uid))

@bot.callback_query_handler(func=lambda c: True)
def buttons(c):
    uid = c.from_user.id
    data = c.data
    if data == "check_join":
        if is_joined(uid):
            bot.send_message(c.message.chat.id, f"Ho gaya! Slot: {len(my_bots(uid))}/{get_limit(uid)} 👇", reply_markup=main_menu(uid))
        else:
            bot.send_message(c.message.chat.id, "Abhi join nahi hua 👆", reply_markup=join_kb())
        return
    if data == "back_home":
        bot.send_message(c.message.chat.id, f"Home aa gaya 👇 Slot: {len(my_bots(uid))}/{get_limit(uid)}", reply_markup=main_menu(uid))
        return
    if data == "upload":
        if is_banned(uid):
            bot.send_message(c.message.chat.id, "Tu ELIMINATED hai ❌")
            return
        if not is_joined(uid):
            bot.send_message(c.message.chat.id, "Pehle Channel Join Karo 👇", reply_markup=join_kb())
            return
        bot.send_message(c.message.chat.id, "📤 Apne Bot ka TOKEN bhejo bhai\n\nJaise:\n`123456:AAH...`\n\nToken BotFather se milega.\nYa apni .py FILE bhej do.")
        return
    if data == "manage":
        mine = my_bots(uid)
        if not mine:
            bot.send_message(c.message.chat.id, "Abhi tera koi bot host nahi hai. 📤 Upload File daba ke kar.", reply_markup=main_menu(uid))
            return
        txt = f"📁 Tere Bots ({len(mine)}/{get_limit(uid)}):\n\n"
        for i, t in enumerate(mine, 1):
            try:
                name = requests.get(f"https://api.telegram.org/bot{t}/getMe", timeout=5).json()["result"]["username"]
                txt += f"{i}. @{name}\n"
            except: txt += f"{i}. Hosted Bot\n"
        txt += "\nBand karne ke liye: `/stop TOKEN`"
        bot.send_message(c.message.chat.id, txt, reply_markup=main_menu(uid))
        return
    if data == "admin_panel":
        if not is_admin(uid):
            bot.send_message(c.message.chat.id, "Ye sirf Admin ke liye hai ❌")
            return
        bot.send_message(c.message.chat.id, "👑 ADMIN PANEL", reply_markup=admin_kb())
        return
    if data == "owner_panel":
        if not is_owner(uid):
            bot.send_message(c.message.chat.id, "Ye sirf Owner ke liye hai ❌")
            return
        bot.send_message(c.message.chat.id, "🔥 OWNER PANEL - Tu hi Owner hai, tu hi Admin hai 👑", reply_markup=owner_kb())
        return
    if data == "admin_users":
        if not is_admin(uid): return
        d = load()
        total = sum(len(v) for v in d["users"].values())
        bot.send_message(c.message.chat.id, f"📊 STATS\nTotal Users: {len(d['users'])}\nTotal Hosted Bots: {total}\nPremium: {len(d['premium'])}\nBanned: {len(d['banned'])}", reply_markup=admin_kb())
        return
    if data == "admin_ban_info":
        bot.send_message(c.message.chat.id, "`/ban USER_ID` likh")
        return
    if data == "admin_unban_info":
        bot.send_message(c.message.chat.id, "`/unban USER_ID` likh")
        return
    if data == "owner_prem_info":
        bot.send_message(c.message.chat.id, "`/addpremium USER_ID` likh - Usko 10 slot mil jayenge")
        return
    if data == "owner_remprem_info":
        bot.send_message(c.message.chat.id, "`/removepremium USER_ID` likh")
        return
    if data == "owner_addadmin_info":
        bot.send_message(c.message.chat.id, "`/addadmin USER_ID` likh")
        return

@bot.message_handler(content_types=['document', 'text'])
def handle_token_or_file(m):
    uid = m.from_user.id
    if m.text and m.text.startswith("/"): return
    if is_banned(uid):
        bot.reply_to(m, "Tu ELIMINATED hai ❌")
        return
    if not is_joined(uid):
        bot.reply_to(m, "Pehle Channel Join Karo 👇", reply_markup=join_kb())
        return
    if m.document:
        bot.reply_to(m, "File mil gayi bhai! 📤 Host kar raha hu...", reply_markup=main_menu(uid))
        return
    if m.text and ":" in m.text and len(m.text) > 20:
        token = m.text.strip()
        limit = get_limit(uid)
        mine = my_bots(uid)
        if len(mine) >= limit:
            bot.reply_to(m, f"Slot full hai! {len(mine)}/{limit}\nPremium ke liye Support pe baat kar 👇", reply_markup=main_menu(uid))
            return
        try:
            r = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=10).json()
            if not r.get("ok"):
                bot.reply_to(m, "Token galat hai bhai!")
                return
            bot_name = r["result"]["username"]
        except:
            bot.reply_to(m, "Token check nahi ho raha.")
            return
        d = load()
        if str(uid) not in d["users"]: d["users"][str(uid)] = []
        d["users"][str(uid)].append(token)
        save(d)
        threading.Thread(target=run_hosted_bot, args=(token,), daemon=True).start()
        bot.reply_to(m, f"Ho gaya! ✅\nBot @{bot_name} HOST ho gaya 🔥\nSlot: {len(mine)+1}/{limit}", reply_markup=main_menu(uid))
        return

@bot.message_handler(commands=['ban'])
def ban_user(m):
    if not is_admin(m.from_user.id): return
    try:
        target = m.text.split()[1]
        d = load()
        if target not in d["banned"]: d["banned"].append(target)
        save(d)
        bot.reply_to(m, f"{target} ko ELIMINATE kar diya ❌")
    except: bot.reply_to(m, "`/ban USER_ID`")
@bot.message_handler(commands=['unban'])
def unban_user(m):
    if not is_admin(m.from_user.id): return
    try:
        target = m.text.split()[1]
        d = load()
        if target in d["banned"]: d["banned"].remove(target)
        save(d)
        bot.reply_to(m, "Unban kar diya ✅")
    except: bot.reply_to(m, "`/unban USER_ID`")
@bot.message_handler(commands=['addpremium'])
def addprem(m):
    if not is_owner(m.from_user.id): return
    try:
        target = m.text.split()[1]
        d = load()
        if target not in d["premium"]: d["premium"].append(target)
        save(d)
        bot.reply_to(m, f"{target} ko Premium de diya ✅ 10 slot")
    except: bot.reply_to(m, "`/addpremium USER_ID`")
@bot.message_handler(commands=['removepremium'])
def remprem(m):
    if not is_owner(m.from_user.id): return
    try:
        target = m.text.split()[1]
        d = load()
        if target in d["premium"]: d["premium"].remove(target)
        save(d)
        bot.reply_to(m, "Premium hata diya.")
    except: bot.reply_to(m, "`/removepremium USER_ID`")
@bot.message_handler(commands=['addadmin'])
def addadmin(m):
    if not is_owner(m.from_user.id): return
    try:
        target = m.text.split()[1]
        d = load()
        if target not in d["admins"]: d["admins"].append(target)
        save(d)
        bot.reply_to(m, f"{target} ko Admin bana diya 👑")
    except: bot.reply_to(m, "`/addadmin USER_ID`")
@bot.message_handler(commands=['stop'])
def stop(m):
    try:
        token = m.text.split()[1]
        d = load()
        uid = str(m.from_user.id)
        if token in d["users"].get(uid, []):
            d["users"][uid].remove(token)
            save(d)
            bot.reply_to(m, "Band kar diya ✅")
        else:
            bot.reply_to(m, "Ye bot tera nahi hai.")
    except: bot.reply_to(m, "`/stop TOKEN`")

# ===== CHALU KARO =====
print("REHAN HOSTING BOT ON hai...")
start_all_saved_bots()
bot.infinity_polling()
