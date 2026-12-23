import asyncio
import os
import sys
import signal
import logging
import subprocess
import re
import importlib.util
import psutil
import sqlite3
import hashlib
import zipfile
import shutil
import html as html_lib
from datetime import datetime, timedelta
from pathlib import Path

from aiogram import Bot, Dispatcher, types, F, BaseMiddleware
from aiogram.filters import Command
from aiogram.types import FSInputFile
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiohttp import web
import aiohttp
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── ENV CONFIG ───────────────────────────────────────
TOKEN = os.getenv('BOT_TOKEN')
OWNER_ID_STR = os.getenv('OWNER_ID')
ADMIN_ID_STR = os.getenv('ADMIN_ID')

if not TOKEN:
    raise ValueError("BOT_TOKEN is required in environment variables.")
if not OWNER_ID_STR:
    raise ValueError("OWNER_ID is required in environment variables.")

OWNER_ID = int(OWNER_ID_STR)
ADMIN_ID = int(ADMIN_ID_STR) if ADMIN_ID_STR else OWNER_ID

DEFAULT_UPDATE_CHANNEL = "https://t.me/+p7dgIHJDOAszZTM1"
DEFAULT_SUPPORT_LINK = "https://t.me/SAND_FEEDBACK_01"
DEFAULT_PREMIUM_LINK = "https://t.me/SAND_FEEDBACK_01"
DEFAULT_YOUTUBE_LINK = "https://youtube.com"

# ── DEFAULT POSTS (BIG PREMIUM UI) ───────────────────
DEFAULT_POSTS = {
    'join_post': (
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "   👑 <b>GOD X TEAM HOSTING</b> 👑\n"
        "   ⚡ <i>24/7 Premium Cloud Server</i>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "🔒 <b>ACCESS VERIFICATION REQUIRED</b>\n\n"
        "👋 Welcome, <b>{name}</b>!\n"
        "🆔 <b>User ID:</b> <code>{id}</code>\n\n"
        "📌 <b>How to Unlock Bot Hosting:</b>\n"
        "1️⃣ Join all required channels below\n"
        "2️⃣ Come back and tap <b>Verify Join</b>\n"
        "3️⃣ Enjoy unlimited 24/7 bot hosting!\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "👇 <i>Join channels &amp; verify now:</i>"
    ),
    'main_post': (
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "   👑 <b>GOD X TEAM HOSTING</b> 👑\n"
        "   ⚡ <i>Premium 24/7 Cloud Panel</i>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "👤 <b>User:</b> {name}\n"
        "🆔 <b>ID:</b> <code>{id}</code>\n"
        "💎 <b>Plan:</b> {plan}\n"
        "📦 <b>Hosted Files:</b> <code>{files}</code>\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "<b>🔥 AVAILABLE FEATURES</b>\n\n"
        "📤 <b>Upload Bots</b> — Python (.py), JS (.js), ZIP\n"
        "📁 <b>Check Files</b> — Start, Stop &amp; Delete Bots\n"
        "⚙️ <b>Auto Installer</b> — Installs packages automatically\n"
        "🎟️ <b>Coupon Code</b> — Redeem for Free Premium\n"
        "⚡ <b>Server Status</b> — 🟢 Online (24/7 Active)\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "👇 <i>Select an option below to get started:</i>"
    ),
    'upload_post': (
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "   📤 <b>UPLOAD BOT FILE</b> 📤\n"
        "   ⚡ <i>Instant Auto-Hosting</i>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "👤 <b>Account Plan:</b> {plan}\n"
        "📦 <b>Total Files Hosted:</b> <code>{files}</code>\n\n"
        "<b>📝 Supported File Formats:</b>\n"
        "• 🐍 Python Script (<code>.py</code>)\n"
        "• 🟨 Node.js Script (<code>.js</code>)\n"
        "• 📦 ZIP Project Archive (<code>.zip</code>)\n\n"
        "<b>💡 How to Host:</b>\n"
        "1️⃣ Send your bot file directly in this chat\n"
        "2️⃣ Wait 2 seconds for upload confirmation\n"
        "3️⃣ Tap <b>Start Bot</b> — No approval needed!\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━"
    ),
    'files_post': (
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "   📁 <b>MY HOSTED FILES</b> 📁\n"
        "   🤖 <i>Bot Control Manager</i>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "🟢 = Bot is currently <b>Running</b>\n"
        "⚪ = Bot is currently <b>Stopped</b>\n\n"
        "👇 <i>Tap any file below to Start, Stop, View Logs, or Delete:</i>"
    ),
    'premium_post': (
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "   💎 <b>GOD X TEAM PREMIUM</b> 💎\n"
        "   🚀 <i>VIP High-Speed Hosting</i>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "{status}\n\n"
        "<b>⚡ PREMIUM VIP BENEFITS:</b>\n"
        "• 🚀 Full Ultra-Fast Dedicated Speed\n"
        "• 👑 VIP Priority 24/7 Cloud Uptime\n"
        "• 🛡️ Smooth Execution &amp; Zero Lag\n"
        "• 💬 Direct Priority Owner Support\n"
        "• 📦 Unlimited File Hosting Access\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "👇 <i>Tap below to upgrade your plan now:</i>"
    ),
}

# ── DEFAULT BUTTON NAMES ─────────────────────────────
DEFAULT_BUTTONS = {
    'btn_upload': "📤 Upload Bots File",
    'btn_check_files': "📁 Check Files",
    'btn_buy_premium': "💎 Buy Premium",
    'btn_buy_premium_now': "💳 Buy Premium Now",
    'btn_coupon': "🎟️ Coupon Code",
    'btn_support': "💬 Support",
    'btn_verify_join': "✅ Verify Join",
}

DEFAULT_SETTINGS = {
    'update_channel': DEFAULT_UPDATE_CHANNEL,
    'support_link': DEFAULT_SUPPORT_LINK,
    'premium_link': DEFAULT_PREMIUM_LINK,
    'youtube_link': DEFAULT_YOUTUBE_LINK,
    'maintenance_mode': '0',
    'update_mode': '0',
    **DEFAULT_POSTS,
    **DEFAULT_BUTTONS,
}

CURRENT_FILE = Path(__file__).resolve()
BASE_DIR = CURRENT_FILE.parent
UPLOAD_BOTS_DIR = BASE_DIR / 'upload_bots'
DATA_DIR = BASE_DIR / 'inf'
DATABASE_PATH = DATA_DIR / 'bot_data.db'

UPLOAD_BOTS_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR.mkdir(exist_ok=True)

bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())
BOT_START_TIME = datetime.now()


# ── COLORED INLINE BUTTON ENGINE ─────────────────────
def ibtn(text, callback_data=None, url=None, style=None, emoji_id=None):
    b = {"text": text}
    if callback_data:
        b["callback_data"] = callback_data
    if url:
        b["url"] = url
    if style:
        b["style"] = style
    if emoji_id:
        b["icon_custom_emoji_id"] = str(emoji_id)
    return b


def _strip_styles(keyboard):
    clean = []
    for row in keyboard:
        clean_row = []
        for btn in row:
            nb = {"text": btn["text"]}
            if "callback_data" in btn:
                nb["callback_data"] = btn["callback_data"]
            if "url" in btn:
                nb["url"] = btn["url"]
            clean_row.append(nb)
        clean.append(clean_row)
    return clean


async def _tg_api(method, payload):
    url = f"https://api.telegram.org/bot{TOKEN}/{method}"
    async with aiohttp.ClientSession() as session:
        async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=15)) as r:
            return await r.json()


async def send_colored(chat_id, text, keyboard, parse_mode="HTML"):
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": parse_mode,
        "reply_markup": {"inline_keyboard": keyboard}
    }
    data = await _tg_api("sendMessage", payload)
    if not data.get("ok"):
        payload["reply_markup"]["inline_keyboard"] = _strip_styles(keyboard)
        data = await _tg_api("sendMessage", payload)
    return data


async def edit_colored(chat_id, message_id, text, keyboard, parse_mode="HTML"):
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": parse_mode,
        "reply_markup": {"inline_keyboard": keyboard}
    }
    data = await _tg_api("editMessageText", payload)
    desc = str(data.get("description", "")).lower()
    if not data.get("ok"):
        if "message is not modified" in desc:
            return {"ok": True, "not_modified": True}
        payload["reply_markup"]["inline_keyboard"] = _strip_styles(keyboard)
        data = await _tg_api("editMessageText", payload)
        if not data.get("ok") and "message is not modified" not in str(data.get("description", "")).lower():
            return await send_colored(chat_id, text, keyboard, parse_mode)
    return data


async def safe_answer(callback: types.CallbackQuery, text: str = None, show_alert: bool = False):
    try:
        await callback.answer(text=text, show_alert=show_alert)
    except Exception:
        pass


# ── RUNTIME STATE ────────────────────────────────────
bot_scripts = {}
script_id_map = {}
user_subscriptions = {}
user_files = {}
banned_users = set()
active_users = set()
admin_ids = {ADMIN_ID, OWNER_ID}
bot_stats = {'total_uploads': 0, 'total_downloads': 0, 'total_runs': 0}
settings_cache = {}
force_channels = []


# ── FSM STATES ───────────────────────────────────────
class AdminStates(StatesGroup):
    add_premium_uid = State()
    add_premium_days = State()
    add_admin_uid = State()
    remove_admin_uid = State()
    broadcast_msg = State()
    edit_link_value = State()
    fj_add_name = State()
    fj_add_url = State()
    fj_add_chat_id = State()
    fj_add_is_admin = State()
    fj_edit_url = State()
    edit_post_value = State()
    edit_btn_value = State()
    owner_msg_user = State()
    owner_update_code = State()
    cp_add_code = State()
    cp_add_days = State()
    cp_add_limit = State()
    user_redeem_coupon = State()


# ── DATABASE ─────────────────────────────────────────
def db_exec(sql, params=(), fetch=None):
    conn = sqlite3.connect(DATABASE_PATH)
    c = conn.cursor()
    c.execute(sql, params)
    res = None
    if fetch == 'one':
        res = c.fetchone()
    elif fetch == 'all':
        res = c.fetchall()
    conn.commit()
    conn.close()
    return res


def init_db():
    conn = sqlite3.connect(DATABASE_PATH)
    c = conn.cursor()
    c.execute('CREATE TABLE IF NOT EXISTS subscriptions (user_id INTEGER PRIMARY KEY, expiry TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS user_files (user_id INTEGER, file_name TEXT, file_type TEXT, upload_date TEXT, PRIMARY KEY (user_id, file_name))')
    c.execute('CREATE TABLE IF NOT EXISTS active_users (user_id INTEGER PRIMARY KEY, join_date TEXT, last_active TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS admins (user_id INTEGER PRIMARY KEY)')
    c.execute('CREATE TABLE IF NOT EXISTS banned_users (user_id INTEGER PRIMARY KEY, banned_date TEXT, reason TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS bot_stats (stat_name TEXT PRIMARY KEY, stat_value INTEGER)')
    c.execute('CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS force_channels (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, url TEXT, chat_id TEXT, is_admin INTEGER DEFAULT 1)')
    c.execute('CREATE TABLE IF NOT EXISTS coupons (code TEXT PRIMARY KEY, days TEXT, max_uses INTEGER, used_count INTEGER DEFAULT 0)')
    c.execute('CREATE TABLE IF NOT EXISTS coupon_redemptions (code TEXT, user_id INTEGER, PRIMARY KEY (code, user_id))')

    cols = [r[1] for r in c.execute('PRAGMA table_info(force_channels)').fetchall()]
    if 'is_admin' not in cols:
        c.execute('ALTER TABLE force_channels ADD COLUMN is_admin INTEGER DEFAULT 1')

    c.execute('INSERT OR IGNORE INTO admins (user_id) VALUES (?)', (OWNER_ID,))
    if ADMIN_ID != OWNER_ID:
        c.execute('INSERT OR IGNORE INTO admins (user_id) VALUES (?)', (ADMIN_ID,))

    for stat in ['total_uploads', 'total_downloads', 'total_runs']:
        c.execute('INSERT OR IGNORE INTO bot_stats (stat_name, stat_value) VALUES (?, 0)', (stat,))

    for k, v in DEFAULT_SETTINGS.items():
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', (k, v))

    conn.commit()
    conn.close()


def load_data():
    global force_channels
    user_subscriptions.clear()
    user_files.clear()
    active_users.clear()
    banned_users.clear()
    admin_ids.clear()
    admin_ids.update({ADMIN_ID, OWNER_ID})
    settings_cache.clear()
    force_channels = []

    conn = sqlite3.connect(DATABASE_PATH)
    c = conn.cursor()

    for user_id, expiry in c.execute('SELECT user_id, expiry FROM subscriptions').fetchall():
        try:
            user_subscriptions[user_id] = {'expiry': datetime.fromisoformat(expiry)}
        except ValueError:
            pass

    for user_id, file_name, file_type in c.execute('SELECT user_id, file_name, file_type FROM user_files').fetchall():
        user_files.setdefault(user_id, []).append((file_name, file_type))

    active_users.update(u for (u,) in c.execute('SELECT user_id FROM active_users').fetchall())
    admin_ids.update(u for (u,) in c.execute('SELECT user_id FROM admins').fetchall())
    banned_users.update(u for (u,) in c.execute('SELECT user_id FROM banned_users').fetchall())

    for stat_name, stat_value in c.execute('SELECT stat_name, stat_value FROM bot_stats').fetchall():
        bot_stats[stat_name] = stat_value

    for k, v in c.execute('SELECT key, value FROM settings').fetchall():
        settings_cache[k] = v

    force_channels = [
        {'id': r[0], 'name': r[1], 'url': r[2], 'chat_id': r[3], 'is_admin': r[4]}
        for r in c.execute('SELECT id, name, url, chat_id, is_admin FROM force_channels ORDER BY id ASC').fetchall()
    ]
    conn.close()


init_db()
load_data()


def get_setting(key, default=''):
    return settings_cache.get(key, default)


def set_setting(key, value):
    settings_cache[key] = str(value)
    db_exec('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', (key, str(value)))


def reload_force_channels():
    global force_channels
    rows = db_exec('SELECT id, name, url, chat_id, is_admin FROM force_channels ORDER BY id ASC', fetch='all') or []
    force_channels = [{'id': r[0], 'name': r[1], 'url': r[2], 'chat_id': r[3], 'is_admin': r[4]} for r in rows]


def is_premium_user(user_id: int) -> bool:
    if user_id in admin_ids:
        return True
    sub = user_subscriptions.get(user_id)
    return bool(sub and sub['expiry'] > datetime.now())


def safe_expiry_from_days(days_int: int) -> datetime:
    max_days = 365000
    clamped = min(max(days_int, 1), max_days)
    return datetime.now() + timedelta(days=clamped)


def get_short_id(user_id: int, file_name: str) -> str:
    sid = hashlib.md5(f"{user_id}:{file_name}".encode()).hexdigest()[:10]
    script_id_map[sid] = (user_id, file_name)
    return sid


# ── AUTO DEPENDENCY INSTALLER ────────────────────────
IMPORT_TO_PIP = {
    'telebot': 'pyTelegramBotAPI', 'telegram': 'python-telegram-bot', 'pyrogram': 'pyrogram',
    'PIL': 'Pillow', 'cv2': 'opencv-python-headless', 'bs4': 'beautifulsoup4', 'yaml': 'PyYAML',
    'dotenv': 'python-dotenv', 'Crypto': 'pycryptodome', 'jwt': 'PyJWT', 'dateutil': 'python-dateutil',
    'discord': 'discord.py', 'yt_dlp': 'yt-dlp', 'websocket': 'websocket-client',
}
STDLIB_MODULES = set(sys.stdlib_module_names) if hasattr(sys, 'stdlib_module_names') else {
    'os', 'sys', 'time', 'json', 're', 'math', 'random', 'datetime', 'collections',
    'subprocess', 'threading', 'asyncio', 'socket', 'io', 'sqlite3', 'hashlib',
    'base64', 'logging', 'pathlib', 'shutil', 'zipfile', 'urllib', 'http', 'signal'
}


def extract_imports(file_path):
    modules = set()
    try:
        content = Path(file_path).read_text(errors='ignore')
        for match in re.finditer(r'^\s*(?:import|from)\s+([a-zA-Z0-9_\.]+)', content, re.MULTILINE):
            modules.add(match.group(1).split('.')[0])
    except Exception:
        pass
    return modules


def install_missing_dependencies(file_path, timeout=90):
    installed, failed = [], []
    for mod in extract_imports(file_path):
        if mod in STDLIB_MODULES or mod == '__future__' or importlib.util.find_spec(mod) is not None:
            continue
        pip_name = IMPORT_TO_PIP.get(mod, mod)
        try:
            r = subprocess.run([sys.executable, '-m', 'pip', 'install', pip_name, '--break-system-packages', '--quiet'],
                               capture_output=True, text=True, timeout=timeout)
            (installed if r.returncode == 0 else failed).append(pip_name)
        except Exception:
            failed.append(pip_name)
    return installed, failed


# ── PROCESS GROUP SPEED CONTROL & HARD STOP ──────────
def _signal_pg(pid: int, sig):
    try:
        os.killpg(os.getpgid(pid), sig)
    except Exception:
        try:
            os.kill(pid, sig)
        except Exception:
            pass


async def _throttle_loop(script_key: str):
    try:
        while script_key in bot_scripts and bot_scripts[script_key].get('speed') == 'slow':
            proc = bot_scripts[script_key]['process']
            if proc.poll() is not None:
                break
            try:
                if hasattr(signal, 'SIGSTOP'):
                    _signal_pg(proc.pid, signal.SIGSTOP)
                    await asyncio.sleep(4.5)
                    if script_key not in bot_scripts or bot_scripts[script_key].get('speed') != 'slow':
                        break
                    _signal_pg(proc.pid, signal.SIGCONT)
                    await asyncio.sleep(0.15)
                else:
                    await asyncio.sleep(1.0)
            except Exception:
                break
    except asyncio.CancelledError:
        pass
    finally:
        info = bot_scripts.get(script_key)
        if info and info['process'].poll() is None and hasattr(signal, 'SIGCONT'):
            _signal_pg(info['process'].pid, signal.SIGCONT)


def set_script_speed(script_key: str, mode: str) -> bool:
    info = bot_scripts.get(script_key)
    if not info:
        return False
    info['speed'] = mode
    old = info.get('throttle_task')
    if old and not old.done():
        old.cancel()
        info['throttle_task'] = None
    if mode == 'slow':
        info['throttle_task'] = asyncio.create_task(_throttle_loop(script_key))
    else:
        if hasattr(signal, 'SIGCONT'):
            _signal_pg(info['process'].pid, signal.SIGCONT)
    return True


def _stop_script(script_key: str) -> bool:
    info = bot_scripts.pop(script_key, None)
    if not info:
        return False
    task = info.get('throttle_task')
    if task and not task.done():
        task.cancel()
    proc = info['process']
    try:
        if hasattr(signal, 'SIGCONT'):
            _signal_pg(proc.pid, signal.SIGCONT)
        if hasattr(signal, 'SIGKILL'):
            _signal_pg(proc.pid, signal.SIGKILL)
        else:
            proc.kill()
        try:
            parent = psutil.Process(proc.pid)
            for ch in parent.children(recursive=True):
                try:
                    ch.kill()
                except Exception:
                    pass
            parent.kill()
        except Exception:
            pass
        try:
            proc.wait(timeout=2)
        except Exception:
            pass
    except Exception as e:
        logger.error(f"Stop error for {script_key}: {e}")
    try:
        lf = info.get('log_file')
        if lf and not lf.closed:
            lf.close()
    except Exception:
        pass
    return True


# ── MIDDLEWARE ───────────────────────────────────────
class AccessMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        user = getattr(event, 'from_user', None)
        if not user or user.id in admin_ids:
            return await handler(event, data)

        if user.id in banned_users:
            if isinstance(event, types.CallbackQuery):
                await safe_answer(event, "🚫 You are banned!", show_alert=True)
            else:
                await event.answer("🚫 <b>ACCESS DENIED</b>\nYou are banned from <b>GOD X TEAM</b>.", parse_mode="HTML")
            return

        if get_setting('maintenance_mode') == '1':
            text = "🛠️ <b>BOT MAINTENANCE</b>\n\n⚠️ <b>GOD X TEAM</b> is under maintenance. Please wait!"
            kb = [[ibtn(get_setting('btn_support', '💬 Support'), url=get_setting('support_link', DEFAULT_SUPPORT_LINK), style="primary")]]
            if isinstance(event, types.CallbackQuery):
                await safe_answer(event, "🛠️ Bot is under maintenance!", show_alert=True)
                await edit_colored(event.message.chat.id, event.message.message_id, text, kb)
            else:
                await send_colored(event.chat.id, text, kb)
            return

        if get_setting('update_mode') == '1':
            text = "🔄 <b>BOT IS UPDATING</b>\n\n🚀 Coming soon — please wait!\nJoin our update channel for live status 👇"
            kb = [
                [ibtn("📢 Update Channel", url=get_setting('update_channel', DEFAULT_UPDATE_CHANNEL), style="primary")],
                [ibtn(get_setting('btn_support', '💬 Support'), url=get_setting('support_link', DEFAULT_SUPPORT_LINK), style="success")]
            ]
            if isinstance(event, types.CallbackQuery):
                await safe_answer(event, "🔄 Bot is updating! Coming soon.", show_alert=True)
                await edit_colored(event.message.chat.id, event.message.message_id, text, kb)
            else:
                await send_colored(event.chat.id, text, kb)
            return

        return await handler(event, data)


dp.message.middleware(AccessMiddleware())
dp.callback_query.middleware(AccessMiddleware())


# ── FORCE JOIN CHECK ─────────────────────────────────
async def check_force_join(user_id: int):
    if user_id in admin_ids or not force_channels:
        return []
    not_joined = []
    for ch in force_channels:
        if int(ch.get('is_admin', 1)) == 0:
            continue
        chat_ref = ch['chat_id'].strip()
        if not chat_ref:
            continue
        try:
            chat_arg = int(chat_ref) if chat_ref.lstrip('-').isdigit() else chat_ref
            member = await bot.get_chat_member(chat_arg, user_id)
            if member.status in ('left', 'kicked'):
                not_joined.append(ch)
        except Exception:
            not_joined.append(ch)
    return not_joined


def get_force_join_keyboard(channels):
    rows = [[ibtn(f"📢 {ch['name']}", url=ch['url'], style="primary")] for ch in channels]
    rows.append([ibtn(get_setting('btn_verify_join', '✅ Verify Join'), callback_data="verify_join", style="success")])
    return rows


def render_post(key: str, user: types.User, extra: dict = None) -> str:
    tpl = get_setting(key, DEFAULT_POSTS.get(key, ''))
    plan = "💎 PREMIUM USER" if is_premium_user(user.id) else "🆓 FREE USER"
    fcount = str(len(user_files.get(user.id, [])))
    text = (
        tpl.replace('{name}', html_lib.escape(user.full_name))
           .replace('{id}', str(user.id))
           .replace('{plan}', plan)
           .replace('{files}', fcount)
    )
    if extra:
        for k, v in extra.items():
            text = text.replace('{' + k + '}', str(v))
    return text


# ── KEYBOARDS (SIDE-BY-SIDE + BIG SUPPORT) ───────────
def get_main_keyboard(user_id: int):
    sup_url = get_setting('support_link', DEFAULT_SUPPORT_LINK)
    rows = [
        [ibtn(get_setting('btn_upload', '📤 Upload Bots File'), callback_data="upload_file", style="success"),
         ibtn(get_setting('btn_check_files', '📁 Check Files'), callback_data="check_files", style="primary")],
        [ibtn(get_setting('btn_buy_premium', '💎 Buy Premium'), callback_data="buy_premium", style="danger"),
         ibtn(get_setting('btn_coupon', '🎟️ Coupon Code'), callback_data="redeem_coupon", style="success")],
        [ibtn(get_setting('btn_support', '💬 Support'), url=sup_url, style="primary")],
    ]
    if user_id in admin_ids:
        rows.append([ibtn("👑 Admin Panel", callback_data="admin_panel", style="danger")])
    return rows


def get_admin_panel_keyboard(user_id: int):
    maint_on = get_setting('maintenance_mode') == '1'
    upd_on = get_setting('update_mode') == '1'
    rows = [
        [ibtn("💎 Add Premium User", callback_data="adm_add_prem", style="success"),
         ibtn("🎟️ Coupon Codes", callback_data="adm_cp_menu", style="success")],
        [ibtn("📢 Broadcast All", callback_data="adm_broadcast", style="primary"),
         ibtn("🔗 Change All Links", callback_data="adm_links", style="primary")],
        [ibtn("➕ Add New Admin", callback_data="adm_add_admin", style="success"),
         ibtn("➖ Remove Admin", callback_data="adm_rem_admin", style="danger")],
        [ibtn("📌 Force-Join Channels", callback_data="adm_fj_menu", style="primary"),
         ibtn("✏️ Edit All Posts", callback_data="adm_posts_menu", style="primary")],
        [ibtn("🔤 Edit Button Names", callback_data="adm_btns_menu", style="primary"),
         ibtn("🚀 Running Bots", callback_data="adm_running", style="primary")],
        [ibtn(f"🛠️ Maintenance: {'ON' if maint_on else 'OFF'}", callback_data="adm_toggle_maint", style="danger" if maint_on else "success"),
         ibtn(f"🔄 Update Mode: {'ON' if upd_on else 'OFF'}", callback_data="adm_toggle_upd", style="danger" if upd_on else "success")],
        [ibtn("👥 Total Users", callback_data="adm_users", style="primary"),
         ibtn("⏱️ Bot Uptime", callback_data="adm_uptime", style="primary")],
        [ibtn("💾 Backup DB", callback_data="adm_backup", style="success"),
         ibtn("🏠 Main Menu", callback_data="back_to_main", style="primary")],
    ]
    if user_id == OWNER_ID:
        rows.insert(-1, [ibtn("🔄 Full Code Change (Owner)", callback_data="own_update_code", style="danger")])
        rows.insert(-1, [
            ibtn("♻️ Normal Reset (Owner)", callback_data="own_normal_reset", style="primary"),
            ibtn("⚠️ Full Reset (Owner)", callback_data="own_full_reset", style="danger")
        ])
    return rows


def build_owner_alert_text(user_name: str, user_id: int, file_name: str, pid: int, speed: str) -> str:
    badge = "💎 <b>PREMIUM USER</b>" if is_premium_user(user_id) else "🆓 <b>FREE USER</b>"
    spd_txt = "⚡ <b>FULL SPEED 🟢</b>" if speed == 'fast' else "🐢 <b>VERY SLOW SPEED 🔴</b>"
    return (
        f"━━━━━━━━━━━━━━━━━━━━━━\n   {badge}\n━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🚀 <b>New Bot Hosted Automatically!</b>\n\n"
        f"👤 <b>User:</b> {html_lib.escape(user_name)}\n"
        f"🆔 <b>ID:</b> <code>{user_id}</code>\n"
        f"📄 <b>File:</b> <code>{html_lib.escape(file_name)}</code>\n"
        f"⚙️ <b>PID:</b> <code>{pid}</code>\n"
        f"📶 <b>Speed:</b> {spd_txt}"
    )


def get_owner_control_keyboard(user_id: int, file_name: str, speed: str = 'fast'):
    sid = get_short_id(user_id, file_name)
    spd_btn = (
        ibtn("🐢 Set Slow Speed", callback_data=f"own_spd:{sid}:slow", style="danger")
        if speed == 'fast'
        else ibtn("⚡ Set Full Speed", callback_data=f"own_spd:{sid}:fast", style="success")
    )
    return [
        [ibtn("🗑️ Delete Bot File", callback_data=f"own_del:{sid}", style="danger"), spd_btn],
        [ibtn("📩 Message / Voice / Photo User", callback_data=f"own_msg:{user_id}", style="primary")]
    ]


def cancel_kb(back_cb="admin_panel"):
    return [[ibtn("❌ Cancel", callback_data=back_cb, style="danger")]]


# ── OWNER NORMAL RESET ───────────────────────────────
@dp.callback_query(F.data == "own_normal_reset")
async def cb_own_normal_reset(callback: types.CallbackQuery):
    if callback.from_user.id != OWNER_ID:
        return await safe_answer(callback, "❌ Owner only!", show_alert=True)
    await safe_answer(callback)
    text = (
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "   ♻️ <b>NORMAL RESET</b> ♻️\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<b>What will be reset:</b>\n"
        "• ✏️ All Posts & Texts\n"
        "• 🔤 All Button Names\n"
        "• 🔗 All Links (Update, Support, Premium, YouTube)\n"
        "• 🛠️ Maintenance & Update Mode → OFF\n\n"
        "<b>What stays SAFE:</b>\n"
        "• ✅ All uploaded user bot files\n"
        "• ✅ All running bots keep running\n"
        "• ✅ All users, Premium plans, Coupons & Force-Join\n\n"
        "Confirm Normal Reset?"
    )
    kb = [
        [ibtn("✅ Yes, Normal Reset Now", callback_data="own_normal_reset_confirm", style="success")],
        [ibtn("❌ Cancel", callback_data="admin_panel", style="danger")]
    ]
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, kb)


@dp.callback_query(F.data == "own_normal_reset_confirm")
async def cb_own_normal_reset_confirm(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != OWNER_ID:
        return await safe_answer(callback, "❌ Owner only!", show_alert=True)
    await state.clear()
    await safe_answer(callback, "♻️ Normal Reset Complete!", show_alert=True)

    conn = sqlite3.connect(DATABASE_PATH)
    c = conn.cursor()
    c.execute('DELETE FROM settings')
    for k, v in DEFAULT_SETTINGS.items():
        c.execute('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', (k, v))
    conn.commit()
    conn.close()

    settings_cache.clear()
    settings_cache.update(DEFAULT_SETTINGS)

    await edit_colored(
        callback.message.chat.id,
        callback.message.message_id,
        "✅ <b>NORMAL RESET COMPLETE!</b>\n\n"
        "✨ All Posts, Texts, Button Names & Links have been reset to default.\n"
        "🚀 All user files and running bots are completely safe!",
        get_admin_panel_keyboard(OWNER_ID)
    )


# ── OWNER FULL RESET ─────────────────────────────────
@dp.callback_query(F.data == "own_full_reset")
async def cb_own_full_reset(callback: types.CallbackQuery):
    if callback.from_user.id != OWNER_ID:
        return await safe_answer(callback, "❌ Owner only!", show_alert=True)
    await safe_answer(callback)
    text = (
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "   ⚠️ <b>FULL BOT RESET</b> ⚠️\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "<b>WARNING:</b> This will wipe everything back to brand-new defaults:\n\n"
        "• 🛑 Stop all running bots & delete all hosted files\n"
        "• ✏️ Reset all Posts, Button Names & Links\n"
        "• 📌 Clear all Force-Join channels & Coupon codes\n"
        "• 💎 Clear Premium users, Extra Admins & Stats\n\n"
        "Are you 100% sure?"
    )
    kb = [
        [ibtn("✅ Yes, Full Reset Now", callback_data="own_full_reset_confirm", style="danger")],
        [ibtn("❌ Cancel", callback_data="admin_panel", style="primary")]
    ]
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, kb)


@dp.callback_query(F.data == "own_full_reset_confirm")
async def cb_own_full_reset_confirm(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != OWNER_ID:
        return await safe_answer(callback, "❌ Owner only!", show_alert=True)
    await state.clear()
    await safe_answer(callback, "♻️ Resetting everything to brand new...", show_alert=True)

    for sk in list(bot_scripts.keys()):
        _stop_script(sk)
    script_id_map.clear()

    try:
        for item in UPLOAD_BOTS_DIR.iterdir():
            if item.is_dir():
                shutil.rmtree(item, ignore_errors=True)
            else:
                item.unlink(missing_ok=True)
    except Exception as e:
        logger.error(f"Reset upload_bots cleanup error: {e}")

    conn = sqlite3.connect(DATABASE_PATH)
    c = conn.cursor()
    for tbl in [
        'subscriptions', 'user_files', 'active_users', 'admins',
        'banned_users', 'bot_stats', 'settings', 'force_channels',
        'coupons', 'coupon_redemptions'
    ]:
        c.execute(f'DELETE FROM {tbl}')
    now = datetime.now().isoformat()
    c.execute('INSERT OR IGNORE INTO active_users (user_id, join_date, last_active) VALUES (?, ?, ?)', (OWNER_ID, now, now))
    conn.commit()
    conn.close()

    init_db()
    load_data()

    await edit_colored(
        callback.message.chat.id,
        callback.message.message_id,
        "✅ <b>FULL RESET COMPLETE!</b>\n\n✨ Everything is now 100% fresh and brand new!",
        get_admin_panel_keyboard(OWNER_ID)
    )


# ── OWNER FULL CODE CHANGE ───────────────────────────
@dp.callback_query(F.data == "own_update_code")
async def cb_own_update_code(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != OWNER_ID:
        return await safe_answer(callback, "❌ Owner only!", show_alert=True)
    await safe_answer(callback)
    await state.set_state(AdminStates.owner_update_code)
    await edit_colored(
        callback.message.chat.id, callback.message.message_id,
        "🔄 <b>FULL CODE CHANGE (OWNER ONLY)</b>\n\nSend your new <b>.py file</b> OR paste the <b>full Python code</b> here:",
        cancel_kb("admin_panel")
    )


@dp.message(AdminStates.owner_update_code)
async def st_own_update_code(message: types.Message, state: FSMContext):
    if message.from_user.id != OWNER_ID:
        await state.clear()
        return

    new_code = None
    if message.document:
        fname = message.document.file_name or ""
        if not fname.lower().endswith(".py"):
            return await message.answer("❌ Please send a valid <code>.py</code> file!", parse_mode="HTML")
        tmp_path = DATA_DIR / "new_app_tmp.py"
        await bot.download(message.document, destination=tmp_path)
        new_code = tmp_path.read_text(encoding="utf-8", errors="ignore")
        tmp_path.unlink(missing_ok=True)
    elif message.text:
        new_code = message.text
    else:
        return await message.answer("❌ Send either a <code>.py</code> file or Python code text.", parse_mode="HTML")

    try:
        compile(new_code, str(CURRENT_FILE), "exec")
    except SyntaxError as e:
        await message.answer(
            f"❌ <b>Syntax Error! Update Cancelled.</b>\nLine {e.lineno}: <code>{html_lib.escape(str(e.msg))}</code>",
            parse_mode="HTML"
        )
        return

    await state.clear()

    try:
        shutil.copy2(CURRENT_FILE, CURRENT_FILE.with_suffix(".py.bak"))
        CURRENT_FILE.write_text(new_code, encoding="utf-8")
    except Exception as e:
        await message.answer(f"❌ Failed to write file: <code>{html_lib.escape(str(e))}</code>", parse_mode="HTML")
        return

    await message.answer("✅ <b>Full Code Updated!</b>\n🔄 <i>Restarting bot now... Wait 3–5 seconds and send /start.</i>", parse_mode="HTML")
    await asyncio.sleep(1.5)
    os.execv(sys.executable, [sys.executable, str(CURRENT_FILE)])


# ── START & FORCE JOIN ───────────────────────────────
@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    user = message.from_user
    active_users.add(user.id)
    now = datetime.now().isoformat()
    db_exec('INSERT OR IGNORE INTO active_users (user_id, join_date, last_active) VALUES (?, ?, ?)', (user.id, now, now))
    db_exec('UPDATE active_users SET last_active = ? WHERE user_id = ?', (now, user.id))

    if force_channels and user.id not in admin_ids:
        await send_colored(message.chat.id, render_post('join_post', user), get_force_join_keyboard(force_channels))
        return

    await send_colored(message.chat.id, render_post('main_post', user), get_main_keyboard(user.id))


@dp.callback_query(F.data == "verify_join")
async def callback_verify_join(callback: types.CallbackQuery):
    user = callback.from_user
    await safe_answer(callback, "⏳ Checking your access...")
    await edit_colored(callback.message.chat.id, callback.message.message_id, "⏳ <b>VERIFYING ACCESS...</b>\n\n🔍 Please wait 1-2 seconds...", [])
    await asyncio.sleep(1.2)

    missing = await check_force_join(user.id)
    if missing:
        await edit_colored(
            callback.message.chat.id, callback.message.message_id,
            "❌ <b>Verification Failed!</b>\n\nPlease join all required channels below first, then tap <b>Verify Join</b>.",
            get_force_join_keyboard(force_channels)
        )
        return

    await edit_colored(callback.message.chat.id, callback.message.message_id, render_post('main_post', user), get_main_keyboard(user.id))


@dp.callback_query(F.data == "back_to_main")
async def callback_back_to_main(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await safe_answer(callback)
    await edit_colored(callback.message.chat.id, callback.message.message_id, render_post('main_post', callback.from_user), get_main_keyboard(callback.from_user.id))


# ── USER REDEEM COUPON CODE ──────────────────────────
@dp.callback_query(F.data == "redeem_coupon")
async def cb_redeem_coupon(callback: types.CallbackQuery, state: FSMContext):
    await safe_answer(callback)
    await state.set_state(AdminStates.user_redeem_coupon)
    await edit_colored(
        callback.message.chat.id, callback.message.message_id,
        "🎟️ <b>REDEEM COUPON CODE</b>\n\nPlease send your <b>Coupon Code</b> below to claim Free Premium:",
        cancel_kb("back_to_main")
    )


@dp.message(AdminStates.user_redeem_coupon)
async def st_user_redeem_coupon(message: types.Message, state: FSMContext):
    if not message.text:
        return await message.answer("❌ Please send a valid coupon code text.")
    code = message.text.strip()
    uid = message.from_user.id
    await state.clear()

    row = db_exec('SELECT code, days, max_uses, used_count FROM coupons WHERE code = ?', (code,), fetch='one')
    if not row:
        await send_colored(message.chat.id, "❌ <b>Invalid Coupon Code!</b>\nPlease check and try again.", get_main_keyboard(uid))
        return

    c_code, c_days_str, max_uses, used_count = row
    if used_count >= max_uses:
        await send_colored(message.chat.id, "❌ <b>Coupon code limit full! Sorry bro.</b>", get_main_keyboard(uid))
        return

    already = db_exec('SELECT 1 FROM coupon_redemptions WHERE code = ? AND user_id = ?', (c_code, uid), fetch='one')
    if already:
        await send_colored(message.chat.id, "⚠️ <b>You have already redeemed this coupon code!</b>", get_main_keyboard(uid))
        return

    days_int = int(c_days_str)
    expiry = safe_expiry_from_days(days_int)
    user_subscriptions[uid] = {'expiry': expiry}
    db_exec('INSERT OR REPLACE INTO subscriptions (user_id, expiry) VALUES (?, ?)', (uid, expiry.isoformat()))
    db_exec('INSERT INTO coupon_redemptions (code, user_id) VALUES (?, ?)', (c_code, uid))
    db_exec('UPDATE coupons SET used_count = used_count + 1 WHERE code = ?', (c_code,))

    await message.answer(
        f"✅ <b>Successfully! Coupon code is redeemed successfully.</b>\n\n🎟️ <b>Code:</b> <code>{html_lib.escape(c_code)}</code>",
        parse_mode="HTML"
    )
    await send_colored(
        message.chat.id,
        f"🎉 <b>Congratulations!</b>\n\n💎 You have successfully received <b>Free Premium</b> for <b>{c_days_str} days</b>!\n🚀 Enjoy full-speed 24/7 hosting on <b>GOD X TEAM</b>.",
        get_main_keyboard(uid)
    )


# ── BUY PREMIUM ──────────────────────────────────────
@dp.callback_query(F.data == "buy_premium")
async def callback_buy_premium(callback: types.CallbackQuery):
    await safe_answer(callback)
    uid = callback.from_user.id
    if is_premium_user(uid):
        exp = user_subscriptions[uid]['expiry'].strftime('%d %b %Y') if uid in user_subscriptions else "Lifetime (Admin)"
        status_line = f"✅ <b>Status:</b> Active Premium (Expires: {exp})"
    else:
        status_line = "🆓 <b>Current Plan:</b> Free User"

    text = render_post('premium_post', callback.from_user, {'status': status_line})
    kb = [
        [ibtn(get_setting('btn_buy_premium_now', '💳 Buy Premium Now'), url=get_setting('premium_link', DEFAULT_PREMIUM_LINK), style="success")],
        [ibtn("🏠 Main Menu", callback_data="back_to_main", style="primary")]
    ]
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, kb)


# ── UPLOAD FILE ──────────────────────────────────────
@dp.callback_query(F.data == "upload_file")
async def callback_upload_file(callback: types.CallbackQuery):
    await safe_answer(callback)
    kb = [
        [ibtn(get_setting('btn_check_files', '📁 Check Files'), callback_data="check_files", style="primary")],
        [ibtn("🏠 Main Menu", callback_data="back_to_main", style="danger")]
    ]
    await edit_colored(callback.message.chat.id, callback.message.message_id, render_post('upload_post', callback.from_user), kb)


@dp.message(F.document)
async def handle_document(message: types.Message):
    user = message.from_user
    user_id = user.id

    missing = await check_force_join(user_id)
    if missing:
        await send_colored(message.chat.id, render_post('join_post', user), get_force_join_keyboard(force_channels))
        return

    document = message.document
    file_name = document.file_name
    file_ext = os.path.splitext(file_name)[1].lower()
    if file_ext not in ['.py', '.js', '.zip']:
        await message.answer("❌ Only <code>.py</code>, <code>.js</code>, and <code>.zip</code> files are supported!", parse_mode="HTML")
        return

    user_folder = UPLOAD_BOTS_DIR / str(user_id)
    user_folder.mkdir(exist_ok=True)
    file_path = user_folder / file_name

    try:
        status_msg = await message.answer(f"📤 <b>Uploading</b> <code>{html_lib.escape(file_name)}</code>...", parse_mode="HTML")
        await bot.download(document, destination=file_path)

        user_files.setdefault(user_id, [])
        if (file_name, file_ext[1:]) not in user_files[user_id]:
            user_files[user_id].append((file_name, file_ext[1:]))

        db_exec('INSERT OR REPLACE INTO user_files (user_id, file_name, file_type, upload_date) VALUES (?, ?, ?, ?)',
                (user_id, file_name, file_ext[1:], datetime.now().isoformat()))
        db_exec('UPDATE bot_stats SET stat_value = stat_value + 1 WHERE stat_name = ?', ('total_uploads',))
        bot_stats['total_uploads'] = bot_stats.get('total_uploads', 0) + 1

        sid = get_short_id(user_id, file_name)
        kb = [
            [ibtn("📦 Extract ZIP", callback_data=f"extract_zip:{sid}", style="success")
             if file_ext == '.zip'
             else ibtn("▶️ Start Bot Now", callback_data=f"run_script:{sid}", style="success"),
             ibtn("🗑️ Delete", callback_data=f"delete_file:{sid}", style="danger")],
            [ibtn(get_setting('btn_check_files', '📁 Check Files'), callback_data="check_files", style="primary"),
             ibtn("🏠 Main Menu", callback_data="back_to_main", style="primary")]
        ]
        await edit_colored(
            status_msg.chat.id, status_msg.message_id,
            f"✅ <b>UPLOAD SUCCESSFUL!</b>\n\n📄 <b>File:</b> <code>{html_lib.escape(file_name)}</code>\n💾 <b>Size:</b> {document.file_size / 1024:.2f} KB",
            kb
        )
    except Exception as e:
        await message.answer(f"❌ Upload failed: <code>{html_lib.escape(str(e))}</code>", parse_mode="HTML")


# ── CHECK FILES -> FILE CONTROL ──────────────────────
@dp.callback_query(F.data == "check_files")
async def callback_check_files(callback: types.CallbackQuery):
    await safe_answer(callback)
    uid = callback.from_user.id
    files = user_files.get(uid, [])

    if not files:
        text = render_post('files_post', callback.from_user) + "\n\n📭 <i>No bot files uploaded yet.</i>"
        kb = [
            [ibtn(get_setting('btn_upload', '📤 Upload Bots File'), callback_data="upload_file", style="success")],
            [ibtn("🏠 Main Menu", callback_data="back_to_main", style="primary")]
        ]
    else:
        text = render_post('files_post', callback.from_user)
        kb = []
        for file_name, _ in files:
            sid = get_short_id(uid, file_name)
            sk = f"{uid}_{file_name}"
            running = sk in bot_scripts and bot_scripts[sk]['process'].poll() is None
            icon = "🟢" if running else "⚪"
            kb.append([ibtn(f"{icon} {file_name}", callback_data=f"file_menu:{sid}", style="success" if running else "primary")])
        kb.append([ibtn("🏠 Main Menu", callback_data="back_to_main", style="danger")])

    await edit_colored(callback.message.chat.id, callback.message.message_id, text, kb)


async def _show_file_menu(chat_id: int, message_id: int, uid: int, file_name: str):
    sid = get_short_id(uid, file_name)
    sk = f"{uid}_{file_name}"
    running = sk in bot_scripts and bot_scripts[sk]['process'].poll() is None
    status = "🟢 Running" if running else "🔴 Stopped"
    ext = Path(file_name).suffix.lower()

    text = (
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"  🤖 <b>BOT FILE CONTROL</b> 🤖\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"📄 <b>File:</b> <code>{html_lib.escape(file_name)}</code>\n"
        f"📊 <b>Status:</b> {status}\n\n"
        f"👇 Manage your hosted bot below:"
    )
    if ext == '.zip':
        act_btn = ibtn("📦 Extract ZIP", callback_data=f"extract_zip:{sid}", style="success")
    elif running:
        act_btn = ibtn("🛑 Stop Bot", callback_data=f"stop_script:{sid}", style="danger")
    else:
        act_btn = ibtn("▶️ Start Bot", callback_data=f"run_script:{sid}", style="success")

    kb = [
        [act_btn, ibtn("🗑️ Delete Bot", callback_data=f"delete_file:{sid}", style="danger")],
        [ibtn("📋 View Logs", callback_data=f"view_log:{sid}", style="primary")],
        [ibtn(get_setting('btn_support', '💬 Support'), url=get_setting('support_link', DEFAULT_SUPPORT_LINK), style="primary")],
        [ibtn("🔙 Back to Files", callback_data="check_files", style="primary"),
         ibtn("🏠 Main Menu", callback_data="back_to_main", style="primary")]
    ]
    await edit_colored(chat_id, message_id, text, kb)


@dp.callback_query(F.data.startswith("file_menu:"))
async def callback_file_menu(callback: types.CallbackQuery):
    await safe_answer(callback)
    target = script_id_map.get(callback.data.split(":", 1)[1])
    if not target:
        return await callback_check_files(callback)
    await _show_file_menu(callback.message.chat.id, callback.message.message_id, target[0], target[1])


@dp.callback_query(F.data.startswith("run_script:"))
async def callback_run_script(callback: types.CallbackQuery):
    target = script_id_map.get(callback.data.split(":", 1)[1])
    if not target:
        return await safe_answer(callback, "❌ File expired, reopen Check Files!", show_alert=True)
    user = callback.from_user
    user_id, file_name = target
    user_folder = UPLOAD_BOTS_DIR / str(user_id)
    file_path = user_folder / file_name

    if not file_path.exists():
        return await safe_answer(callback, "❌ File not found!", show_alert=True)

    script_key = f"{user_id}_{file_name}"
    if script_key in bot_scripts and bot_scripts[script_key]['process'].poll() is None:
        return await safe_answer(callback, "⚠️ Bot is already running!", show_alert=True)

    await safe_answer(callback, "🚀 Starting bot...")
    file_ext = file_path.suffix.lower()
    try:
        log_file = open(user_folder / f"{file_path.stem}.log", 'w')
        if file_ext == '.py':
            dep_msg = await callback.message.answer("⚙️ <i>Checking dependencies...</i>", parse_mode="HTML")
            installed, failed = await asyncio.to_thread(install_missing_dependencies, file_path)
            if installed:
                log_file.write(f"[AUTO-INSTALLER] Installed: {', '.join(installed)}\n")
            if failed:
                log_file.write(f"[AUTO-INSTALLER] Failed: {', '.join(failed)}\n")
            log_file.flush()
            try:
                await dep_msg.delete()
            except Exception:
                pass
            process = subprocess.Popen(
                [sys.executable, str(file_path)],
                cwd=str(user_folder), stdout=log_file, stderr=log_file,
                start_new_session=True
            )
        elif file_ext == '.js':
            process = subprocess.Popen(
                ['node', str(file_path)],
                cwd=str(user_folder), stdout=log_file, stderr=log_file,
                start_new_session=True
            )
        else:
            log_file.close()
            return

        bot_scripts[script_key] = {
            'process': process, 'file_name': file_name, 'script_owner_id': user_id,
            'owner_name': user.full_name, 'start_time': datetime.now(),
            'user_folder': str(user_folder), 'type': file_ext[1:],
            'log_file': log_file, 'speed': 'fast', 'throttle_task': None
        }
        db_exec('UPDATE bot_stats SET stat_value = stat_value + 1 WHERE stat_name = ?', ('total_runs',))
        bot_stats['total_runs'] = bot_stats.get('total_runs', 0) + 1

        try:
            alert_txt = build_owner_alert_text(user.full_name, user_id, file_name, process.pid, 'fast')
            await send_colored(OWNER_ID, alert_txt, get_owner_control_keyboard(user_id, file_name, 'fast'))
        except Exception:
            pass

        await _show_file_menu(callback.message.chat.id, callback.message.message_id, user_id, file_name)
    except Exception as e:
        await callback.message.answer(f"❌ Error starting bot: <code>{html_lib.escape(str(e))}</code>", parse_mode="HTML")


@dp.callback_query(F.data.startswith("stop_script:"))
async def callback_stop_script(callback: types.CallbackQuery):
    sid = callback.data.split(":", 1)[1]
    target = script_id_map.get(sid)
    if target:
        uid, file_name = target
        _stop_script(f"{uid}_{file_name}")
        await safe_answer(callback, "🛑 Bot force-stopped successfully!", show_alert=True)
        await _show_file_menu(callback.message.chat.id, callback.message.message_id, uid, file_name)
    else:
        _stop_script(sid)
        await safe_answer(callback, "🛑 Bot stopped!", show_alert=True)
        await callback_check_files(callback)


@dp.callback_query(F.data.startswith("delete_file:"))
async def callback_delete_file(callback: types.CallbackQuery):
    target = script_id_map.get(callback.data.split(":", 1)[1])
    if not target:
        return await safe_answer(callback, "❌ File not found!", show_alert=True)
    uid, file_name = target
    _stop_script(f"{uid}_{file_name}")
    (UPLOAD_BOTS_DIR / str(uid) / file_name).unlink(missing_ok=True)
    if uid in user_files:
        user_files[uid] = [f for f in user_files[uid] if f[0] != file_name]
    db_exec('DELETE FROM user_files WHERE user_id = ? AND file_name = ?', (uid, file_name))
    await safe_answer(callback, "🗑️ Bot file deleted!", show_alert=True)
    await callback_check_files(callback)


@dp.callback_query(F.data.startswith("extract_zip:"))
async def callback_extract_zip(callback: types.CallbackQuery):
    target = script_id_map.get(callback.data.split(":", 1)[1])
    if not target:
        return await safe_answer(callback, "❌ File not found!", show_alert=True)
    uid, file_name = target
    user_folder = UPLOAD_BOTS_DIR / str(uid)
    zip_path = user_folder / file_name
    if not zip_path.exists() or not zipfile.is_zipfile(zip_path):
        return await safe_answer(callback, "❌ Invalid ZIP!", show_alert=True)
    try:
        with zipfile.ZipFile(zip_path, 'r') as zf:
            zf.extractall(user_folder)
            names = zf.namelist()
        now = datetime.now().isoformat()
        for ef in names:
            if ef.endswith('/'):
                continue
            p = Path(ef)
            if p.suffix.lower() in ['.py', '.js']:
                src, dst = user_folder / ef, user_folder / p.name
                if src.exists() and src != dst:
                    src.rename(dst)
                user_files.setdefault(uid, [])
                if (p.name, p.suffix[1:].lower()) not in user_files[uid]:
                    user_files[uid].append((p.name, p.suffix[1:].lower()))
                db_exec('INSERT OR REPLACE INTO user_files (user_id, file_name, file_type, upload_date) VALUES (?, ?, ?, ?)',
                        (uid, p.name, p.suffix[1:].lower(), now))
        user_files[uid] = [f for f in user_files.get(uid, []) if f[0] != file_name]
        db_exec('DELETE FROM user_files WHERE user_id = ? AND file_name = ?', (uid, file_name))
        zip_path.unlink(missing_ok=True)
        await safe_answer(callback, "✅ ZIP extracted!", show_alert=True)
        await callback_check_files(callback)
    except Exception as e:
        await safe_answer(callback, f"❌ Error: {e}", show_alert=True)


@dp.callback_query(F.data.startswith("view_log:"))
async def callback_view_log(callback: types.CallbackQuery):
    sid = callback.data.split(":", 1)[1]
    target = script_id_map.get(sid)
    if not target:
        return await safe_answer(callback, "❌ File not found!", show_alert=True)
    uid, file_name = target
    log_path = UPLOAD_BOTS_DIR / str(uid) / f"{Path(file_name).stem}.log"
    if not log_path.exists():
        return await safe_answer(callback, "❌ No logs yet. Start the bot first!", show_alert=True)
    await safe_answer(callback)
    content = log_path.read_text(errors='replace').strip() or "(No output yet)"
    if len(content) > 3400:
        content = "...(truncated)...\n" + content[-3400:]
    sk = f"{uid}_{file_name}"
    st = "🟢 Running" if (sk in bot_scripts and bot_scripts[sk]['process'].poll() is None) else "🔴 Stopped"
    text = f"📋 <b>SCRIPT LOGS</b>\n📄 <code>{html_lib.escape(file_name)}</code> | {st}\n\n<pre>{html_lib.escape(content)}</pre>"
    kb = [[ibtn("🔄 Refresh", callback_data=f"view_log:{sid}", style="success"),
           ibtn("🔙 Back", callback_data=f"file_menu:{sid}", style="primary")]]
    await send_colored(callback.message.chat.id, text, kb)


# ── OWNER HOSTING CONTROLS ───────────────────────────
@dp.callback_query(F.data.startswith("own_del:"))
async def callback_owner_delete_bot(callback: types.CallbackQuery):
    if callback.from_user.id != OWNER_ID:
        return await safe_answer(callback, "❌ Owner only!", show_alert=True)
    target = script_id_map.get(callback.data.split(":", 1)[1])
    if not target:
        return await safe_answer(callback, "❌ Reference expired!", show_alert=True)
    target_uid, file_name = target
    _stop_script(f"{target_uid}_{file_name}")
    (UPLOAD_BOTS_DIR / str(target_uid) / file_name).unlink(missing_ok=True)
    if target_uid in user_files:
        user_files[target_uid] = [f for f in user_files[target_uid] if f[0] != file_name]
    db_exec('DELETE FROM user_files WHERE user_id = ? AND file_name = ?', (target_uid, file_name))
    try:
        await bot.send_message(target_uid, f"🗑️ Your bot <code>{html_lib.escape(file_name)}</code> was stopped and deleted by Owner.", parse_mode="HTML")
    except Exception:
        pass
    await safe_answer(callback, "🗑️ Bot force-stopped & deleted!", show_alert=True)
    try:
        await callback.message.edit_text(callback.message.html_text + "\n\n🔴 <b>STATUS: DELETED BY OWNER</b>", parse_mode="HTML")
    except Exception:
        pass


@dp.callback_query(F.data.startswith("own_spd:"))
async def callback_owner_speed(callback: types.CallbackQuery):
    if callback.from_user.id != OWNER_ID:
        return await safe_answer(callback, "❌ Owner only!", show_alert=True)
    _, sid, mode = callback.data.split(":", 2)
    target = script_id_map.get(sid)
    if not target:
        return await safe_answer(callback, "❌ Reference expired!", show_alert=True)
    target_uid, file_name = target
    sk = f"{target_uid}_{file_name}"
    info = bot_scripts.get(sk)
    if not info or info['process'].poll() is not None:
        return await safe_answer(callback, "⚠️ Bot is not currently running!", show_alert=True)

    set_script_speed(sk, mode)
    label = "🐢 VERY SLOW SPEED" if mode == 'slow' else "⚡ FULL SPEED"
    await safe_answer(callback, f"✅ Speed updated to {label}!", show_alert=True)

    new_txt = build_owner_alert_text(
        info.get('owner_name', str(target_uid)),
        target_uid, file_name, info['process'].pid, mode
    )
    await edit_colored(
        callback.message.chat.id, callback.message.message_id,
        new_txt, get_owner_control_keyboard(target_uid, file_name, mode)
    )


@dp.callback_query(F.data.startswith("own_msg:"))
async def callback_owner_msg_start(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != OWNER_ID:
        return await safe_answer(callback, "❌ Owner only!", show_alert=True)
    await safe_answer(callback)
    target_uid = int(callback.data.split(":", 1)[1])
    await state.set_state(AdminStates.owner_msg_user)
    await state.update_data(target_uid=target_uid)
    await send_colored(callback.message.chat.id, f"📩 Send any <b>text, voice, photo, or video</b> for user <code>{target_uid}</code>:", cancel_kb("back_to_main"))


@dp.message(AdminStates.owner_msg_user)
async def process_owner_msg_user(message: types.Message, state: FSMContext):
    target_uid = (await state.get_data()).get('target_uid')
    await state.clear()
    try:
        await bot.copy_message(chat_id=target_uid, from_chat_id=message.chat.id, message_id=message.message_id)
        await message.answer(f"✅ Delivered to <code>{target_uid}</code>!", parse_mode="HTML")
    except Exception as e:
        await message.answer(f"❌ Failed: <code>{html_lib.escape(str(e))}</code>", parse_mode="HTML")


# ── ADMIN PANEL ──────────────────────────────────────
@dp.message(Command("admin"))
async def cmd_admin(message: types.Message, state: FSMContext):
    await state.clear()
    if message.from_user.id not in admin_ids:
        return await message.answer("❌ <b>Access Denied!</b>", parse_mode="HTML")
    text = f"👑 <b>GOD X TEAM ADMIN PANEL</b>\n\n👥 Users: <b>{len(active_users)}</b> | 🚀 Running: <b>{len(bot_scripts)}</b>"
    await send_colored(message.chat.id, text, get_admin_panel_keyboard(message.from_user.id))


@dp.callback_query(F.data == "admin_panel")
async def callback_admin_panel(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    text = f"👑 <b>GOD X TEAM ADMIN PANEL</b>\n\n👥 Users: <b>{len(active_users)}</b> | 🚀 Running: <b>{len(bot_scripts)}</b>"
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, get_admin_panel_keyboard(callback.from_user.id))


# ── ADMIN COUPON CODE MANAGEMENT ─────────────────────
@dp.callback_query(F.data == "adm_cp_menu")
async def cb_adm_cp_menu(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    rows_db = db_exec('SELECT code, days, max_uses, used_count FROM coupons', fetch='all') or []
    text = f"🎟️ <b>COUPON CODES ({len(rows_db)})</b>\n\n"
    kb = []
    for code, days, max_u, used in rows_db:
        text += f"• <code>{html_lib.escape(code)}</code> — <b>{days} days</b> ({used}/{max_u} used)\n"
        kb.append([ibtn(f"🗑️ Delete {code[:15]}", callback_data=f"cp_del:{code}", style="danger")])
    kb.append([ibtn("➕ Create New Coupon Code", callback_data="cp_add", style="success")])
    kb.append([ibtn("🔙 Back to Admin Panel", callback_data="admin_panel", style="primary")])
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, kb)


@dp.callback_query(F.data == "cp_add")
async def cb_cp_add(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    await state.set_state(AdminStates.cp_add_code)
    await edit_colored(callback.message.chat.id, callback.message.message_id, "🎟️ <b>Step 1/3:</b> Send any <b>Coupon Code Name</b> (e.g. <code>GODFREE99</code>):", cancel_kb("adm_cp_menu"))


@dp.message(AdminStates.cp_add_code)
async def st_cp_code(message: types.Message, state: FSMContext):
    await state.update_data(cp_code=message.text.strip())
    await state.set_state(AdminStates.cp_add_days)
    await send_colored(message.chat.id, "📅 <b>Step 2/3:</b> How many <b>Days</b> of Premium should this coupon give?", cancel_kb("adm_cp_menu"))


@dp.message(AdminStates.cp_add_days)
async def st_cp_days(message: types.Message, state: FSMContext):
    val = message.text.strip()
    if not val.isdigit() or int(val) <= 0:
        return await message.answer("❌ Please send a valid positive number of days:")
    await state.update_data(cp_days=val)
    await state.set_state(AdminStates.cp_add_limit)
    await send_colored(message.chat.id, "👥 <b>Step 3/3:</b> Enter the <b>User Limit</b>:", cancel_kb("adm_cp_menu"))


@dp.message(AdminStates.cp_add_limit)
async def st_cp_limit(message: types.Message, state: FSMContext):
    val = message.text.strip()
    if not val.isdigit() or int(val) <= 0:
        return await message.answer("❌ Please send a valid positive number for user limit:")
    data = await state.get_data()
    await state.clear()
    db_exec('INSERT OR REPLACE INTO coupons (code, days, max_uses, used_count) VALUES (?, ?, ?, 0)',
            (data['cp_code'], data['cp_days'], int(val)))
    await send_colored(
        message.chat.id,
        f"✅ <b>Done! Coupon Code Created.</b>\n\n🎟️ <code>{html_lib.escape(data['cp_code'])}</code>\n📅 Days: {data['cp_days']}\n👥 Limit: {val}",
        get_admin_panel_keyboard(message.from_user.id)
    )


@dp.callback_query(F.data.startswith("cp_del:"))
async def cb_cp_del(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    code = callback.data.split(":", 1)[1]
    db_exec('DELETE FROM coupons WHERE code = ?', (code,))
    db_exec('DELETE FROM coupon_redemptions WHERE code = ?', (code,))
    await safe_answer(callback, "🗑️ Coupon deleted!", show_alert=True)
    await cb_adm_cp_menu(callback)


# ── FORCE-JOIN CHANNELS ──────────────────────────────
@dp.callback_query(F.data == "adm_fj_menu")
async def cb_adm_fj_menu(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    reload_force_channels()
    text = f"📌 <b>FORCE-JOIN CHANNELS ({len(force_channels)})</b>\n\n"
    rows = []
    for idx, ch in enumerate(force_channels, 1):
        chk = "✅ Check ON" if int(ch.get('is_admin', 1)) == 1 else "⚡ No Check"
        text += f"{idx}. <b>{html_lib.escape(ch['name'])}</b> [{chk}]\n   🔗 {html_lib.escape(ch['url'])}\n\n"
        rows.append([
            ibtn(f"✏️ Edit Link #{idx}", callback_data=f"fj_edit:{ch['id']}", style="primary"),
            ibtn(f"🗑️ Remove #{idx}", callback_data=f"fj_del:{ch['id']}", style="danger")
        ])
    rows.append([ibtn("➕ Add Force-Join Channel", callback_data="fj_add", style="success")])
    rows.append([ibtn("🔙 Back to Admin Panel", callback_data="admin_panel", style="primary")])
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, rows)


@dp.callback_query(F.data == "fj_add")
async def cb_fj_add(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    await state.set_state(AdminStates.fj_add_name)
    await edit_colored(callback.message.chat.id, callback.message.message_id, "➕ <b>Step 1/4:</b> Send the <b>Channel Button Name</b>:", cancel_kb("adm_fj_menu"))


@dp.message(AdminStates.fj_add_name)
async def st_fj_name(message: types.Message, state: FSMContext):
    await state.update_data(fj_name=message.text.strip())
    await state.set_state(AdminStates.fj_add_url)
    await send_colored(message.chat.id, "🔗 <b>Step 2/4:</b> Send the <b>Channel Link</b>:", cancel_kb("adm_fj_menu"))


@dp.message(AdminStates.fj_add_url)
async def st_fj_url(message: types.Message, state: FSMContext):
    await state.update_data(fj_url=message.text.strip())
    await state.set_state(AdminStates.fj_add_chat_id)
    await send_colored(message.chat.id, "🆔 <b>Step 3/4:</b> Send the <b>Channel ID</b> (<code>-100...</code>) or <code>@username</code>:", cancel_kb("adm_fj_menu"))


@dp.message(AdminStates.fj_add_chat_id)
async def st_fj_chat_id(message: types.Message, state: FSMContext):
    await state.update_data(fj_chat_id=message.text.strip())
    await state.set_state(AdminStates.fj_add_is_admin)
    kb = [[ibtn("✅ Yes", callback_data="fj_adm_ans:1", style="success"),
           ibtn("❌ No", callback_data="fj_adm_ans:0", style="danger")]]
    await send_colored(message.chat.id, "🛡️ <b>Step 4/4: Have you made this bot an Admin in this channel?</b>", kb)


@dp.callback_query(F.data.startswith("fj_adm_ans:"))
async def cb_fj_adm_ans(callback: types.CallbackQuery, state: FSMContext):
    is_adm = int(callback.data.split(":", 1)[1])
    data = await state.get_data()
    await state.clear()
    await safe_answer(callback, "✅ Channel Saved!", show_alert=True)
    db_exec('INSERT INTO force_channels (name, url, chat_id, is_admin) VALUES (?, ?, ?, ?)',
            (data.get('fj_name', 'Join Channel'), data.get('fj_url', DEFAULT_UPDATE_CHANNEL), data.get('fj_chat_id', ''), is_adm))
    reload_force_channels()
    await edit_colored(callback.message.chat.id, callback.message.message_id, "✅ <b>Done! Force-Join Channel Added.</b>", get_admin_panel_keyboard(callback.from_user.id))


@dp.callback_query(F.data.startswith("fj_edit:"))
async def cb_fj_edit(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    await state.set_state(AdminStates.fj_edit_url)
    await state.update_data(fj_edit_id=int(callback.data.split(":", 1)[1]))
    await edit_colored(callback.message.chat.id, callback.message.message_id, "🔗 Send the new <b>Channel Link</b>:", cancel_kb("adm_fj_menu"))


@dp.message(AdminStates.fj_edit_url)
async def st_fj_edit_url(message: types.Message, state: FSMContext):
    cid = (await state.get_data())['fj_edit_id']
    await state.clear()
    db_exec('UPDATE force_channels SET url = ? WHERE id = ?', (message.text.strip(), cid))
    reload_force_channels()
    await send_colored(message.chat.id, "✅ <b>Force-Join link updated!</b>", get_admin_panel_keyboard(message.from_user.id))


@dp.callback_query(F.data.startswith("fj_del:"))
async def cb_fj_del(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    db_exec('DELETE FROM force_channels WHERE id = ?', (int(callback.data.split(":", 1)[1]),))
    reload_force_channels()
    await safe_answer(callback, "🗑️ Removed!", show_alert=True)
    await cb_adm_fj_menu(callback)


# ── CHANGE LINKS / POSTS / BUTTON NAMES ──────────────
@dp.callback_query(F.data == "adm_links")
async def cb_adm_links(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    kb = [
        [ibtn("📢 Change Update Channel Link", callback_data="edit_lnk:update_channel", style="primary")],
        [ibtn("💬 Change Support Link", callback_data="edit_lnk:support_link", style="success")],
        [ibtn("💎 Change Buy Premium Link", callback_data="edit_lnk:premium_link", style="danger")],
        [ibtn("🎥 Change YouTube Link", callback_data="edit_lnk:youtube_link", style="primary")],
        [ibtn("🔙 Back to Admin Panel", callback_data="admin_panel", style="danger")]
    ]
    await edit_colored(callback.message.chat.id, callback.message.message_id, "🔗 <b>CHANGE ALL LINKS</b>", kb)


@dp.callback_query(F.data.startswith("edit_lnk:"))
async def cb_edit_lnk(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    key = callback.data.split(":", 1)[1]
    await state.set_state(AdminStates.edit_link_value)
    await state.update_data(link_key=key)
    await edit_colored(callback.message.chat.id, callback.message.message_id, f"🔗 Send the new URL for <b>{key}</b>:", cancel_kb("adm_links"))


@dp.message(AdminStates.edit_link_value)
async def st_edit_lnk_val(message: types.Message, state: FSMContext):
    key = (await state.get_data())['link_key']
    await state.clear()
    set_setting(key, message.text.strip())
    await send_colored(message.chat.id, f"✅ <b>{key} updated!</b>", get_admin_panel_keyboard(message.from_user.id))


@dp.callback_query(F.data == "adm_posts_menu")
async def cb_adm_posts_menu(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    kb = [
        [ibtn("✏️ Edit Join Channel Post", callback_data="edit_post:join_post", style="primary")],
        [ibtn("✏️ Edit Main Home Post", callback_data="edit_post:main_post", style="primary")],
        [ibtn("✏️ Edit Upload File Post", callback_data="edit_post:upload_post", style="success")],
        [ibtn("✏️ Edit Check Files Post", callback_data="edit_post:files_post", style="success")],
        [ibtn("✏️ Edit Buy Premium Post", callback_data="edit_post:premium_post", style="danger")],
        [ibtn("🔙 Back to Admin Panel", callback_data="admin_panel", style="danger")]
    ]
    await edit_colored(callback.message.chat.id, callback.message.message_id, "✏️ <b>EDIT ALL POSTS</b>", kb)


@dp.callback_query(F.data.startswith("edit_post:"))
async def cb_edit_post_start(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    key = callback.data.split(":", 1)[1]
    await state.set_state(AdminStates.edit_post_value)
    await state.update_data(post_key=key)
    await edit_colored(callback.message.chat.id, callback.message.message_id, f"✏️ Send the new HTML text for <b>{key}</b>:", cancel_kb("adm_posts_menu"))


@dp.message(AdminStates.edit_post_value)
async def st_edit_post_val(message: types.Message, state: FSMContext):
    key = (await state.get_data())['post_key']
    await state.clear()
    set_setting(key, message.html_text)
    await send_colored(message.chat.id, f"✅ <b>{key} updated!</b>", get_admin_panel_keyboard(message.from_user.id))


@dp.callback_query(F.data == "adm_btns_menu")
async def cb_adm_btns_menu(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    kb = [
        [ibtn(f"✏️ {get_setting('btn_upload')}", callback_data="edit_btn:btn_upload", style="success")],
        [ibtn(f"✏️ {get_setting('btn_check_files')}", callback_data="edit_btn:btn_check_files", style="primary")],
        [ibtn(f"✏️ {get_setting('btn_buy_premium')}", callback_data="edit_btn:btn_buy_premium", style="danger")],
        [ibtn(f"✏️ {get_setting('btn_buy_premium_now')}", callback_data="edit_btn:btn_buy_premium_now", style="danger")],
        [ibtn(f"✏️ {get_setting('btn_coupon')}", callback_data="edit_btn:btn_coupon", style="success")],
        [ibtn(f"✏️ {get_setting('btn_support')}", callback_data="edit_btn:btn_support", style="primary")],
        [ibtn(f"✏️ {get_setting('btn_verify_join')}", callback_data="edit_btn:btn_verify_join", style="success")],
        [ibtn("🔙 Back to Admin Panel", callback_data="admin_panel", style="danger")]
    ]
    await edit_colored(callback.message.chat.id, callback.message.message_id, "🔤 <b>EDIT BUTTON NAMES</b>", kb)


@dp.callback_query(F.data.startswith("edit_btn:"))
async def cb_edit_btn_start(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    key = callback.data.split(":", 1)[1]
    await state.set_state(AdminStates.edit_btn_value)
    await state.update_data(btn_key=key)
    await edit_colored(callback.message.chat.id, callback.message.message_id, f"🔤 Send the new name for <b>{get_setting(key)}</b>:", cancel_kb("adm_btns_menu"))


@dp.message(AdminStates.edit_btn_value)
async def st_edit_btn_val(message: types.Message, state: FSMContext):
    key = (await state.get_data())['btn_key']
    await state.clear()
    set_setting(key, message.text.strip())
    await send_colored(message.chat.id, "✅ <b>Button name updated!</b>", get_admin_panel_keyboard(message.from_user.id))


# ── OTHER ADMIN ACTIONS ──────────────────────────────
@dp.callback_query(F.data == "adm_add_prem")
async def cb_adm_add_prem(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    await state.set_state(AdminStates.add_premium_uid)
    await edit_colored(callback.message.chat.id, callback.message.message_id, "💎 Send the user's <b>Chat ID</b>:", cancel_kb())


@dp.message(AdminStates.add_premium_uid)
async def st_add_prem_uid(message: types.Message, state: FSMContext):
    if not message.text or not message.text.strip().isdigit():
        return await message.answer("❌ Send a valid numeric User ID:")
    await state.update_data(prem_uid=int(message.text.strip()))
    await state.set_state(AdminStates.add_premium_days)
    await send_colored(message.chat.id, "📅 Enter number of <b>Days</b> for Premium:", cancel_kb())


@dp.message(AdminStates.add_premium_days)
async def st_add_prem_days(message: types.Message, state: FSMContext):
    if not message.text or not message.text.strip().isdigit():
        return await message.answer("❌ Send a valid number of days:")
    uid = (await state.get_data())['prem_uid']
    days = int(message.text.strip())
    await state.clear()
    exp = safe_expiry_from_days(days)
    user_subscriptions[uid] = {'expiry': exp}
    db_exec('INSERT OR REPLACE INTO subscriptions (user_id, expiry) VALUES (?, ?)', (uid, exp.isoformat()))
    await send_colored(message.chat.id, f"✅ <b>Done!</b> User <code>{uid}</code> is now Premium for <b>{days} days</b>.", get_admin_panel_keyboard(message.from_user.id))


@dp.callback_query(F.data == "adm_add_admin")
async def cb_adm_add_admin(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    await state.set_state(AdminStates.add_admin_uid)
    await edit_colored(callback.message.chat.id, callback.message.message_id, "➕ Send the new admin's <b>User ID</b>:", cancel_kb())


@dp.message(AdminStates.add_admin_uid)
async def st_add_admin_uid(message: types.Message, state: FSMContext):
    if not message.text or not message.text.strip().isdigit():
        return await message.answer("❌ Invalid User ID:")
    new_id = int(message.text.strip())
    await state.clear()
    admin_ids.add(new_id)
    db_exec('INSERT OR IGNORE INTO admins (user_id) VALUES (?)', (new_id,))
    await send_colored(message.chat.id, f"✅ <b>Done! This admin successfully completed.</b> (<code>{new_id}</code>)", get_admin_panel_keyboard(message.from_user.id))


@dp.callback_query(F.data == "adm_rem_admin")
async def cb_adm_rem_admin(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != OWNER_ID:
        return await safe_answer(callback, "❌ Owner only!", show_alert=True)
    await safe_answer(callback)
    await state.set_state(AdminStates.remove_admin_uid)
    await edit_colored(callback.message.chat.id, callback.message.message_id, "➖ Send the Admin <b>User ID</b> to remove:", cancel_kb())


@dp.message(AdminStates.remove_admin_uid)
async def st_rem_admin_uid(message: types.Message, state: FSMContext):
    if not message.text or not message.text.strip().isdigit():
        return await message.answer("❌ Invalid User ID:")
    rem_id = int(message.text.strip())
    await state.clear()
    if rem_id != OWNER_ID:
        admin_ids.discard(rem_id)
        db_exec('DELETE FROM admins WHERE user_id = ?', (rem_id,))
    await send_colored(message.chat.id, f"✅ Admin <code>{rem_id}</code> removed.", get_admin_panel_keyboard(message.from_user.id))


@dp.callback_query(F.data == "adm_broadcast")
async def cb_adm_broadcast(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    await state.set_state(AdminStates.broadcast_msg)
    await edit_colored(callback.message.chat.id, callback.message.message_id, f"📢 Send any <b>text, voice, photo, or video</b> to broadcast to <b>{len(active_users)}</b> users:", cancel_kb())


@dp.message(AdminStates.broadcast_msg)
async def st_broadcast_msg(message: types.Message, state: FSMContext):
    await state.clear()
    sent, failed = 0, 0
    for uid in list(active_users):
        if uid in banned_users:
            continue
        try:
            await bot.copy_message(chat_id=uid, from_chat_id=message.chat.id, message_id=message.message_id)
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            failed += 1
    await send_colored(message.chat.id, f"✅ <b>Broadcast Complete!</b>\n📤 Sent: {sent} | ❌ Failed: {failed}", get_admin_panel_keyboard(message.from_user.id))


@dp.callback_query(F.data == "adm_toggle_maint")
async def cb_toggle_maint(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    nv = '0' if get_setting('maintenance_mode') == '1' else '1'
    set_setting('maintenance_mode', nv)
    await safe_answer(callback, f"🛠️ Maintenance: {'ON' if nv == '1' else 'OFF'}", show_alert=True)
    await callback_admin_panel(callback, state)


@dp.callback_query(F.data == "adm_toggle_upd")
async def cb_toggle_upd(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    nv = '0' if get_setting('update_mode') == '1' else '1'
    set_setting('update_mode', nv)
    await safe_answer(callback, f"🔄 Update Mode: {'ON' if nv == '1' else 'OFF'}", show_alert=True)
    await callback_admin_panel(callback, state)


@dp.callback_query(F.data == "adm_users")
async def cb_adm_users(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    prem = sum(1 for d in user_subscriptions.values() if d['expiry'] > datetime.now())
    text = f"👥 <b>USERS OVERVIEW</b>\n\n👤 Total: <b>{len(active_users)}</b>\n💎 Premium: <b>{prem}</b>\n👑 Admins: <b>{len(admin_ids)}</b>"
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, [[ibtn("🔙 Back", callback_data="admin_panel", style="primary")]])


@dp.callback_query(F.data == "adm_running")
async def cb_adm_running(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    alive = {k: v for k, v in bot_scripts.items() if v['process'].poll() is None}
    text = f"🚀 <b>RUNNING BOTS ({len(alive)})</b>\n\n" + ("\n".join(
        f"• <code>{html_lib.escape(v['file_name'])}</code> (UID: <code>{v['script_owner_id']}</code>) | {'⚡ Fast' if v.get('speed') == 'fast' else '🐢 Slow'}"
        for v in alive.values()
    ) or "💤 None")
    rows = [[ibtn(f"🛑 Stop {v['file_name'][:15]}", callback_data=f"stop_script:{get_short_id(v['script_owner_id'], v['file_name'])}", style="danger")] for v in alive.values()]
    rows.append([ibtn("🔙 Back", callback_data="admin_panel", style="primary")])
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, rows)


@dp.callback_query(F.data == "adm_uptime")
async def cb_adm_uptime(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback)
    d = datetime.now() - BOT_START_TIME
    h, r = divmod(d.seconds, 3600)
    m, s = divmod(r, 60)
    text = f"⏱️ <b>BOT UPTIME</b>\n\n⏳ {d.days}d {h}h {m}m {s}s\n💻 CPU: {psutil.cpu_percent()}% | 🧠 RAM: {psutil.virtual_memory().percent}%"
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, [[ibtn("🔙 Back", callback_data="admin_panel", style="primary")]])


@dp.callback_query(F.data == "adm_backup")
async def cb_adm_backup(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await safe_answer(callback, "❌ Admin only!", show_alert=True)
    await safe_answer(callback, "✅ Sending backup...")
    bp = DATA_DIR / f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
    conn = sqlite3.connect(DATABASE_PATH)
    bconn = sqlite3.connect(bp)
    conn.backup(bconn)
    bconn.close()
    conn.close()
    await callback.message.answer_document(FSInputFile(bp), caption="💾 <b>GOD X TEAM Database Backup</b>", parse_mode="HTML")
    bp.unlink(missing_ok=True)


# ── WEB SERVER & KEEP ALIVE ──────────────────────────
async def web_server():
    app = web.Application()
    app.router.add_get('/', lambda req: web.Response(text="GOD X TEAM Hosting Bot is Online!"))
    app.router.add_get('/health', lambda req: web.Response(text="ok"))
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv('PORT', 5000))
    await web.TCPSite(runner, '0.0.0.0', port).start()
    logger.info(f"Web server started on port {port}")


async def keep_alive():
    url = os.getenv('RENDER_EXTERNAL_URL')
    if not url:
        return
    await asyncio.sleep(60)
    while True:
        try:
            async with aiohttp.ClientSession() as s:
                await s.get(url + '/health', timeout=aiohttp.ClientTimeout(total=20))
        except Exception:
            pass
        await asyncio.sleep(600)


async def main():
    logger.info("Starting GOD X TEAM Hosting Bot...")
    asyncio.create_task(web_server())
    asyncio.create_task(keep_alive())
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
