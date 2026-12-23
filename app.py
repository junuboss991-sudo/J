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
import json
import zipfile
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

BOT_NAME = "24/7 FREE HOSTING"
DEFAULT_UPDATE_CHANNEL = "https://t.me/+p7dgIHJDOAszZTM1"
DEFAULT_SUPPORT_LINK = "https://t.me/SAND_FEEDBACK_01"
DEFAULT_YOUTUBE_LINK = "https://youtube.com"

DEFAULT_JOIN_POST = (
    "╔══════════════════════════╗\n"
    "   👑 <b>GOD X TEAM HOSTING</b> 👑\n"
    "╚══════════════════════════╝\n\n"
    "🔒 <b>ACCESS VERIFICATION REQUIRED</b>\n\n"
    "👋 Welcome, <b>{name}</b>!\n"
    "To unlock our <b>24/7 High-Speed Bot Hosting</b>, please join all required channels below and tap <b>Verify Join</b>."
)

DEFAULT_MAIN_POST = (
    "╔══════════════════════════╗\n"
    "   👑 <b>GOD X TEAM HOSTING</b> 👑\n"
    "   ⚡ <i>Premium 24/7 Cloud Panel</i>\n"
    "╚══════════════════════════╝\n\n"
    "👤 <b>User:</b> {name}\n"
    "🆔 <b>ID:</b> <code>{id}</code>\n"
    "💎 <b>Plan:</b> {plan}\n"
    "📦 <b>Hosted Files:</b> {files}\n\n"
    "━━━━━━━━━━━━━━━━━━━━━━\n"
    "<b>🔥 PREMIUM FEATURES</b>\n"
    "• 📤 Instant Upload (.py, .js, .zip)\n"
    "• ⚙️ Auto Dependency Installer\n"
    "• ⚡ Ultra-Fast 24/7 Cloud Execution\n"
    "• 📊 Real-Time Logs & Speed Control\n"
    "━━━━━━━━━━━━━━━━━━━━━━\n"
    "👇 <i>Select an option below to get started:</i>"
)

BASE_DIR = Path(__file__).parent.absolute()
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
    """
    style options:
      "primary" -> Blue
      "success" -> Green
      "danger"  -> Red
    """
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
    if not data.get("ok") and "message is not modified" not in str(data.get("description", "")).lower():
        payload["reply_markup"]["inline_keyboard"] = _strip_styles(keyboard)
        data = await _tg_api("editMessageText", payload)
    return data


async def edit_colored_markup(chat_id, message_id, keyboard):
    payload = {
        "chat_id": chat_id,
        "message_id": message_id,
        "reply_markup": {"inline_keyboard": keyboard}
    }
    data = await _tg_api("editMessageReplyMarkup", payload)
    if not data.get("ok") and "message is not modified" not in str(data.get("description", "")).lower():
        payload["reply_markup"]["inline_keyboard"] = _strip_styles(keyboard)
        data = await _tg_api("editMessageReplyMarkup", payload)
    return data


# ── RUNTIME STATE ────────────────────────────────────
bot_scripts = {}
script_id_map = {}
user_subscriptions = {}
user_files = {}
user_favorites = {}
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
    edit_update_link = State()
    edit_support_link = State()
    edit_youtube_link = State()
    fj_add_name = State()
    fj_add_url = State()
    fj_add_chat_id = State()
    fj_edit_url = State()
    edit_join_post = State()
    edit_main_post = State()
    owner_msg_user = State()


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
    c.execute('''CREATE TABLE IF NOT EXISTS subscriptions
                 (user_id INTEGER PRIMARY KEY, expiry TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS user_files
                 (user_id INTEGER, file_name TEXT, file_type TEXT, upload_date TEXT,
                  PRIMARY KEY (user_id, file_name))''')
    c.execute('''CREATE TABLE IF NOT EXISTS active_users
                 (user_id INTEGER PRIMARY KEY, join_date TEXT, last_active TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS admins
                 (user_id INTEGER PRIMARY KEY)''')
    c.execute('''CREATE TABLE IF NOT EXISTS banned_users
                 (user_id INTEGER PRIMARY KEY, banned_date TEXT, reason TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS favorites
                 (user_id INTEGER, file_name TEXT, PRIMARY KEY (user_id, file_name))''')
    c.execute('''CREATE TABLE IF NOT EXISTS bot_stats
                 (stat_name TEXT PRIMARY KEY, stat_value INTEGER)''')
    c.execute('''CREATE TABLE IF NOT EXISTS settings
                 (key TEXT PRIMARY KEY, value TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS force_channels
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, url TEXT, chat_id TEXT)''')

    c.execute('INSERT OR IGNORE INTO admins (user_id) VALUES (?)', (OWNER_ID,))
    if ADMIN_ID != OWNER_ID:
        c.execute('INSERT OR IGNORE INTO admins (user_id) VALUES (?)', (ADMIN_ID,))

    for stat in ['total_uploads', 'total_downloads', 'total_runs']:
        c.execute('INSERT OR IGNORE INTO bot_stats (stat_name, stat_value) VALUES (?, 0)', (stat,))

    defaults = {
        'update_channel': DEFAULT_UPDATE_CHANNEL,
        'support_link': DEFAULT_SUPPORT_LINK,
        'youtube_link': DEFAULT_YOUTUBE_LINK,
        'maintenance_mode': '0',
        'update_mode': '0',
        'join_post': DEFAULT_JOIN_POST,
        'main_post': DEFAULT_MAIN_POST,
    }
    for k, v in defaults.items():
        c.execute('INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)', (k, v))

    conn.commit()
    conn.close()


def load_data():
    global force_channels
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

    for user_id, file_name in c.execute('SELECT user_id, file_name FROM favorites').fetchall():
        user_favorites.setdefault(user_id, []).append(file_name)

    for stat_name, stat_value in c.execute('SELECT stat_name, stat_value FROM bot_stats').fetchall():
        bot_stats[stat_name] = stat_value

    for k, v in c.execute('SELECT key, value FROM settings').fetchall():
        settings_cache[k] = v

    force_channels = [
        {'id': row[0], 'name': row[1], 'url': row[2], 'chat_id': row[3]}
        for row in c.execute('SELECT id, name, url, chat_id FROM force_channels ORDER BY id ASC').fetchall()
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
    rows = db_exec('SELECT id, name, url, chat_id FROM force_channels ORDER BY id ASC', fetch='all') or []
    force_channels = [{'id': r[0], 'name': r[1], 'url': r[2], 'chat_id': r[3]} for r in rows]


def is_premium_user(user_id: int) -> bool:
    if user_id in admin_ids:
        return True
    sub = user_subscriptions.get(user_id)
    return bool(sub and sub['expiry'] > datetime.now())


def get_short_id(user_id: int, file_name: str) -> str:
    sid = hashlib.md5(f"{user_id}:{file_name}".encode()).hexdigest()[:10]
    script_id_map[sid] = (user_id, file_name)
    return sid


# ── AUTO DEPENDENCY INSTALLER ────────────────────────
IMPORT_TO_PIP = {
    'telebot': 'pyTelegramBotAPI',
    'telegram': 'python-telegram-bot',
    'pyrogram': 'pyrogram',
    'tgcrypto': 'TgCrypto',
    'PIL': 'Pillow',
    'cv2': 'opencv-python-headless',
    'bs4': 'beautifulsoup4',
    'yaml': 'PyYAML',
    'dotenv': 'python-dotenv',
    'Crypto': 'pycryptodome',
    'Cryptodome': 'pycryptodomex',
    'jwt': 'PyJWT',
    'dateutil': 'python-dateutil',
    'discord': 'discord.py',
    'yt_dlp': 'yt-dlp',
    'youtube_dl': 'youtube-dl',
    'sklearn': 'scikit-learn',
    'websocket': 'websocket-client',
    'serial': 'pyserial',
}

STDLIB_MODULES = set(sys.stdlib_module_names) if hasattr(sys, 'stdlib_module_names') else {
    'os', 'sys', 'time', 'json', 're', 'math', 'random', 'datetime', 'collections',
    'itertools', 'functools', 'subprocess', 'threading', 'asyncio', 'socket', 'io',
    'sqlite3', 'hashlib', 'base64', 'logging', 'pathlib', 'shutil', 'zipfile',
    'urllib', 'http', 'email', 'csv', 'string', 'copy', 'typing', 'traceback',
    'signal', 'struct', 'queue', 'multiprocessing', 'abc', 'enum', 'uuid', 'glob'
}


def extract_imports(file_path):
    modules = set()
    try:
        content = Path(file_path).read_text(errors='ignore')
        for match in re.finditer(r'^\s*(?:import|from)\s+([a-zA-Z0-9_\.]+)', content, re.MULTILINE):
            modules.add(match.group(1).split('.')[0])
    except Exception as e:
        logger.error(f"Import extraction error: {e}")
    return modules


def install_missing_dependencies(file_path, timeout=90):
    modules = extract_imports(file_path)
    installed, failed = [], []
    for mod in modules:
        if mod in STDLIB_MODULES or mod == '__future__':
            continue
        if importlib.util.find_spec(mod) is not None:
            continue
        pip_name = IMPORT_TO_PIP.get(mod, mod)
        try:
            result = subprocess.run(
                [sys.executable, '-m', 'pip', 'install', pip_name, '--break-system-packages', '--quiet'],
                capture_output=True, text=True, timeout=timeout
            )
            if result.returncode == 0:
                installed.append(pip_name)
            else:
                failed.append(pip_name)
        except Exception as e:
            logger.error(f"pip install error for {pip_name}: {e}")
            failed.append(pip_name)
    return installed, failed


# ── PROCESS SPEED CONTROL & STOP ─────────────────────
async def _throttle_loop(script_key: str):
    try:
        while script_key in bot_scripts and bot_scripts[script_key].get('speed') == 'slow':
            proc = bot_scripts[script_key]['process']
            if proc.poll() is not None:
                break
            try:
                p = psutil.Process(proc.pid)
                try:
                    p.nice(19)
                except Exception:
                    pass
                if hasattr(signal, 'SIGSTOP'):
                    for ch in p.children(recursive=True):
                        try:
                            os.kill(ch.pid, signal.SIGSTOP)
                        except Exception:
                            pass
                    os.kill(proc.pid, signal.SIGSTOP)
                    await asyncio.sleep(0.65)
                    for ch in p.children(recursive=True):
                        try:
                            os.kill(ch.pid, signal.SIGCONT)
                        except Exception:
                            pass
                    os.kill(proc.pid, signal.SIGCONT)
                    await asyncio.sleep(0.20)
                else:
                    await asyncio.sleep(1.0)
            except Exception:
                break
    except asyncio.CancelledError:
        pass
    finally:
        info = bot_scripts.get(script_key)
        if info and info['process'].poll() is None and hasattr(signal, 'SIGCONT'):
            try:
                p = psutil.Process(info['process'].pid)
                for ch in p.children(recursive=True):
                    try:
                        os.kill(ch.pid, signal.SIGCONT)
                    except Exception:
                        pass
                os.kill(info['process'].pid, signal.SIGCONT)
            except Exception:
                pass


def set_script_speed(script_key: str, mode: str) -> bool:
    info = bot_scripts.get(script_key)
    if not info:
        return False
    info['speed'] = mode
    old_task = info.get('throttle_task')
    if old_task and not old_task.done():
        old_task.cancel()
        info['throttle_task'] = None

    if mode == 'slow':
        info['throttle_task'] = asyncio.create_task(_throttle_loop(script_key))
    else:
        try:
            p = psutil.Process(info['process'].pid)
            if hasattr(signal, 'SIGCONT'):
                for ch in p.children(recursive=True):
                    try:
                        os.kill(ch.pid, signal.SIGCONT)
                    except Exception:
                        pass
                os.kill(info['process'].pid, signal.SIGCONT)
            try:
                p.nice(0)
            except Exception:
                pass
        except Exception:
            pass
    return True


def _stop_script(script_key: str) -> bool:
    info = bot_scripts.get(script_key)
    if not info:
        return False
    task = info.get('throttle_task')
    if task and not task.done():
        task.cancel()
    try:
        lf = info.get('log_file')
        if lf and not lf.closed:
            lf.close()
        parent = psutil.Process(info['process'].pid)
        if hasattr(signal, 'SIGCONT'):
            try:
                os.kill(info['process'].pid, signal.SIGCONT)
            except Exception:
                pass
        for ch in parent.children(recursive=True):
            try:
                if hasattr(signal, 'SIGCONT'):
                    os.kill(ch.pid, signal.SIGCONT)
                ch.terminate()
            except Exception:
                pass
        parent.terminate()
    except Exception:
        pass
    bot_scripts.pop(script_key, None)
    return True


# ── MIDDLEWARE (BAN / MAINTENANCE / UPDATE MODE) ─────
class AccessMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        user = getattr(event, 'from_user', None)
        if not user:
            return await handler(event, data)

        uid = user.id
        if uid in admin_ids:
            return await handler(event, data)

        if uid in banned_users:
            text = "🚫 <b>ACCESS DENIED</b>\n\nYou are banned from using <b>GOD X TEAM</b> Hosting."
            if isinstance(event, types.CallbackQuery):
                await event.answer("🚫 You are banned!", show_alert=True)
            else:
                await event.answer(text, parse_mode="HTML")
            return

        if get_setting('maintenance_mode') == '1':
            text = (
                "╔══════════════════════════╗\n"
                "   🛠️ <b>BOT MAINTENANCE</b> 🛠️\n"
                "╚══════════════════════════╝\n\n"
                "⚠️ <b>GOD X TEAM</b> is currently under maintenance.\n"
                "Please check back shortly!"
            )
            kb = [[ibtn("💬 Support", url=get_setting('support_link', DEFAULT_SUPPORT_LINK), style="primary")]]
            if isinstance(event, types.CallbackQuery):
                await event.answer("🛠️ Bot is under maintenance!", show_alert=True)
                await edit_colored(event.message.chat.id, event.message.message_id, text, kb)
            else:
                await send_colored(event.chat.id, text, kb)
            return

        if get_setting('update_mode') == '1':
            text = (
                "╔══════════════════════════╗\n"
                "   🔄 <b>BOT IS UPDATING</b> 🔄\n"
                "╚══════════════════════════╝\n\n"
                "🚀 <b>GOD X TEAM</b> is receiving a major update!\n"
                "✨ <b>Coming soon — please wait!</b>\n\n"
                "Join our update channel for live status 👇"
            )
            kb = [
                [ibtn("📢 Update Channel", url=get_setting('update_channel', DEFAULT_UPDATE_CHANNEL), style="primary")],
                [ibtn("💬 Support", url=get_setting('support_link', DEFAULT_SUPPORT_LINK), style="success")]
            ]
            if isinstance(event, types.CallbackQuery):
                await event.answer("🔄 Bot is updating! Coming soon.", show_alert=True)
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
        chat_ref = ch['chat_id'].strip()
        if not chat_ref:
            continue
        try:
            chat_arg = int(chat_ref) if chat_ref.lstrip('-').isdigit() else chat_ref
            member = await bot.get_chat_member(chat_arg, user_id)
            if member.status in ('left', 'kicked'):
                not_joined.append(ch)
        except Exception as e:
            logger.warning(f"Force-join check error for {chat_ref}: {e}")
            not_joined.append(ch)
    return not_joined


def get_force_join_keyboard(channels):
    rows = []
    for ch in channels:
        rows.append([ibtn(f"📢 {ch['name']}", url=ch['url'], style="primary")])
    rows.append([ibtn("✅ Verify Join", callback_data="verify_join", style="success")])
    return rows


def render_join_post(user: types.User) -> str:
    tpl = get_setting('join_post', DEFAULT_JOIN_POST)
    return tpl.replace('{name}', html_lib.escape(user.full_name)).replace('{id}', str(user.id))


def render_main_post(user: types.User) -> str:
    tpl = get_setting('main_post', DEFAULT_MAIN_POST)
    plan = "💎 PREMIUM USER" if is_premium_user(user.id) else "🆓 FREE USER"
    fcount = len(user_files.get(user.id, []))
    return (
        tpl.replace('{name}', html_lib.escape(user.full_name))
           .replace('{id}', str(user.id))
           .replace('{plan}', plan)
           .replace('{files}', str(fcount))
    )


# ── COLORED KEYBOARDS ────────────────────────────────
def get_main_keyboard(user_id: int):
    upd_url = get_setting('update_channel', DEFAULT_UPDATE_CHANNEL)
    sup_url = get_setting('support_link', DEFAULT_SUPPORT_LINK)
    rows = [
        [ibtn("📤 Upload Bot File", callback_data="upload_file", style="success"),
         ibtn("📁 My Hosted Files", callback_data="check_files", style="primary")],
        [ibtn("💎 Buy Premium", callback_data="buy_premium", style="danger"),
         ibtn("⚡ Server Speed", callback_data="bot_speed", style="primary")],
        [ibtn("📊 My Statistics", callback_data="statistics", style="primary"),
         ibtn("🔍 Search Files", callback_data="search_files", style="primary")],
        [ibtn("📢 Updates Channel", url=upd_url, style="success"),
         ibtn("💬 Support", url=sup_url, style="primary")],
    ]
    if user_id in admin_ids:
        rows.append([ibtn("👑 Admin Panel", callback_data="admin_panel", style="danger")])
    return rows


def get_admin_panel_keyboard(user_id: int):
    maint_on = get_setting('maintenance_mode') == '1'
    upd_on = get_setting('update_mode') == '1'
    rows = [
        [ibtn("💎 Add Premium User", callback_data="adm_add_prem", style="success"),
         ibtn("📢 Broadcast All", callback_data="adm_broadcast", style="primary")],
        [ibtn("➕ Add New Admin", callback_data="adm_add_admin", style="success"),
         ibtn("➖ Remove Admin", callback_data="adm_rem_admin", style="danger")],
        [ibtn("🔗 Change Links", callback_data="adm_links", style="primary"),
         ibtn("📌 Force-Join Channels", callback_data="adm_fj_menu", style="primary")],
        [ibtn(f"🛠️ Maintenance: {'ON' if maint_on else 'OFF'}", callback_data="adm_toggle_maint", style="danger" if maint_on else "success"),
         ibtn(f"🔄 Update Mode: {'ON' if upd_on else 'OFF'}", callback_data="adm_toggle_upd", style="danger" if upd_on else "success")],
        [ibtn("👥 Total Users", callback_data="adm_users", style="primary"),
         ibtn("🚀 Running Bots", callback_data="adm_running", style="primary")],
        [ibtn("⏱️ Bot Uptime", callback_data="adm_uptime", style="primary"),
         ibtn("💾 Backup DB", callback_data="adm_backup", style="success")],
    ]
    if user_id == OWNER_ID:
        rows.append([
            ibtn("✏️ Edit Join Post (Owner)", callback_data="own_edit_join", style="danger"),
            ibtn("✏️ Edit Main Post (Owner)", callback_data="own_edit_main", style="danger")
        ])
    rows.append([ibtn("🏠 Main Menu", callback_data="back_to_main", style="primary")])
    return rows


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


# ── USER COMMANDS & FORCE JOIN ───────────────────────
@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    user = message.from_user
    user_id = user.id
    active_users.add(user_id)
    now = datetime.now().isoformat()
    db_exec('INSERT OR IGNORE INTO active_users (user_id, join_date, last_active) VALUES (?, ?, ?)', (user_id, now, now))
    db_exec('UPDATE active_users SET last_active = ? WHERE user_id = ?', (now, user_id))

    missing = await check_force_join(user_id)
    if missing:
        await send_colored(message.chat.id, render_join_post(user), get_force_join_keyboard(force_channels))
        return

    await send_colored(message.chat.id, render_main_post(user), get_main_keyboard(user_id))


@dp.callback_query(F.data == "verify_join")
async def callback_verify_join(callback: types.CallbackQuery):
    user = callback.from_user
    await callback.answer("⏳ Checking your channel membership...")
    try:
        await callback.message.edit_text(
            "╔══════════════════════════╗\n"
            "   ⏳ <b>VERIFYING ACCESS...</b>\n"
            "╚══════════════════════════╝\n\n"
            "🔍 Checking channel membership, please wait 1-2 seconds...",
            parse_mode="HTML"
        )
    except Exception:
        pass

    await asyncio.sleep(1.5)
    missing = await check_force_join(user.id)
    if missing:
        await edit_colored(
            callback.message.chat.id,
            callback.message.message_id,
            "❌ <b>Verification Failed!</b>\n\nPlease join <b>all required channels</b> below first, then tap <b>Verify Join</b> again.",
            get_force_join_keyboard(force_channels)
        )
        return

    await edit_colored(
        callback.message.chat.id,
        callback.message.message_id,
        render_main_post(user),
        get_main_keyboard(user.id)
    )


@dp.callback_query(F.data == "back_to_main")
async def callback_back_to_main(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await edit_colored(
        callback.message.chat.id,
        callback.message.message_id,
        render_main_post(callback.from_user),
        get_main_keyboard(callback.from_user.id)
    )
    await callback.answer()


# ── BUY PREMIUM ──────────────────────────────────────
@dp.callback_query(F.data == "buy_premium")
async def callback_buy_premium(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    sup_url = get_setting('support_link', DEFAULT_SUPPORT_LINK)
    if is_premium_user(user_id):
        exp = user_subscriptions[user_id]['expiry'].strftime('%d %b %Y, %I:%M %p') if user_id in user_subscriptions else "Lifetime (Admin)"
        status_line = f"✅ <b>Status:</b> Active Premium\n📅 <b>Expires:</b> {exp}"
    else:
        status_line = "🆓 <b>Current Plan:</b> Free User"

    text = (
        "╔══════════════════════════╗\n"
        "   💎 <b>GOD X TEAM PREMIUM</b> 💎\n"
        "╚══════════════════════════╝\n\n"
        f"{status_line}\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "<b>⚡ PREMIUM BENEFITS:</b>\n"
        "• 🚀 Full Ultra-Fast Dedicated Speed\n"
        "• 👑 VIP Priority 24/7 Cloud Hosting\n"
        "• 🛡️ Zero Throttling & Smooth Execution\n"
        "• 💬 Priority Owner Support\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "Contact support below to upgrade your account instantly! 👇"
    )
    kb = [
        [ibtn("💳 Buy Premium (Contact Support)", url=sup_url, style="success")],
        [ibtn("🏠 Main Menu", callback_data="back_to_main", style="primary")]
    ]
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, kb)
    await callback.answer()


# ── FILE UPLOAD & HOSTING ────────────────────────────
@dp.callback_query(F.data == "upload_file")
async def callback_upload_file(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    plan = "💎 PREMIUM USER" if is_premium_user(user_id) else "🆓 FREE USER"
    text = (
        "╔══════════════════════════╗\n"
        "   📤 <b>UPLOAD BOT FILE</b> 📤\n"
        "╚══════════════════════════╝\n\n"
        f"👤 <b>Plan:</b> {plan}\n"
        f"📦 <b>Your Files:</b> {len(user_files.get(user_id, []))}\n\n"
        "<b>📝 Supported Formats:</b>\n"
        "• 🐍 Python (<code>.py</code>)\n"
        "• 🟨 Node.js (<code>.js</code>)\n"
        "• 📦 ZIP Archive (<code>.zip</code>)\n\n"
        "⚡ <b>Auto-Hosting Enabled:</b> Just send your file here — no approval needed!"
    )
    kb = [
        [ibtn("📁 My Hosted Files", callback_data="check_files", style="primary")],
        [ibtn("🏠 Main Menu", callback_data="back_to_main", style="danger")]
    ]
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, kb)
    await callback.answer()


@dp.message(F.document)
async def handle_document(message: types.Message):
    user = message.from_user
    user_id = user.id

    missing = await check_force_join(user_id)
    if missing:
        await send_colored(message.chat.id, render_join_post(user), get_force_join_keyboard(force_channels))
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
        status_msg = await message.answer(
            f"📤 <b>Uploading...</b>\n📄 <code>{html_lib.escape(file_name)}</code>\n▓▓▓░░░░░░░ 30%",
            parse_mode="HTML"
        )
        await bot.download(document, destination=file_path)

        user_files.setdefault(user_id, [])
        if (file_name, file_ext[1:]) not in user_files[user_id]:
            user_files[user_id].append((file_name, file_ext[1:]))

        db_exec(
            'INSERT OR REPLACE INTO user_files (user_id, file_name, file_type, upload_date) VALUES (?, ?, ?, ?)',
            (user_id, file_name, file_ext[1:], datetime.now().isoformat())
        )
        db_exec('UPDATE bot_stats SET stat_value = stat_value + 1 WHERE stat_name = ?', ('total_uploads',))
        bot_stats['total_uploads'] = bot_stats.get('total_uploads', 0) + 1

        if file_ext == '.zip':
            kb = [
                [ibtn("📦 Extract ZIP", callback_data=f"extract_zip:{file_name}", style="success"),
                 ibtn("🗑️ Delete", callback_data=f"delete_file:{file_name}", style="danger")],
                [ibtn("📁 My Files", callback_data="check_files", style="primary"),
                 ibtn("🏠 Main Menu", callback_data="back_to_main", style="primary")]
            ]
        else:
            kb = [
                [ibtn("▶️ Host & Run Now", callback_data=f"run_script:{file_name}", style="success"),
                 ibtn("🗑️ Delete", callback_data=f"delete_file:{file_name}", style="danger")],
                [ibtn("📁 My Files", callback_data="check_files", style="primary"),
                 ibtn("🏠 Main Menu", callback_data="back_to_main", style="primary")]
            ]

        await edit_colored(
            status_msg.chat.id,
            status_msg.message_id,
            "╔══════════════════════════╗\n"
            "   ✅ <b>UPLOAD SUCCESSFUL</b> ✅\n"
            "╚══════════════════════════╝\n\n"
            f"📄 <b>File:</b> <code>{html_lib.escape(file_name)}</code>\n"
            f"💾 <b>Size:</b> {document.file_size / 1024:.2f} KB\n"
            f"⚡ <b>Status:</b> Ready to Host (Auto-Approved)",
            kb
        )
    except Exception as e:
        logger.error(f"Upload error: {e}")
        await message.answer(f"❌ Upload failed: <code>{html_lib.escape(str(e))}</code>", parse_mode="HTML")


@dp.callback_query(F.data.startswith("run_script:"))
async def callback_run_script(callback: types.CallbackQuery):
    user = callback.from_user
    user_id = user.id
    file_name = callback.data.split(":", 1)[1]
    user_folder = UPLOAD_BOTS_DIR / str(user_id)
    file_path = user_folder / file_name

    if not file_path.exists():
        await callback.answer("❌ File not found!", show_alert=True)
        return

    script_key = f"{user_id}_{file_name}"
    if script_key in bot_scripts and bot_scripts[script_key]['process'].poll() is None:
        await callback.answer("⚠️ This bot is already running!", show_alert=True)
        return

    file_ext = file_path.suffix.lower()
    try:
        log_file_path = user_folder / f"{file_path.stem}.log"
        log_file = open(log_file_path, 'w')

        if file_ext == '.py':
            dep_msg = await callback.message.answer("⚙️ <i>Checking & installing dependencies...</i>", parse_mode="HTML")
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
            process = subprocess.Popen([sys.executable, str(file_path)], cwd=str(user_folder), stdout=log_file, stderr=log_file)
        elif file_ext == '.js':
            process = subprocess.Popen(['node', str(file_path)], cwd=str(user_folder), stdout=log_file, stderr=log_file)
        else:
            log_file.close()
            await callback.answer("❌ Cannot run this file type!", show_alert=True)
            return

        bot_scripts[script_key] = {
            'process': process,
            'file_name': file_name,
            'script_owner_id': user_id,
            'start_time': datetime.now(),
            'user_folder': str(user_folder),
            'type': file_ext[1:],
            'log_file': log_file,
            'speed': 'fast',
            'throttle_task': None
        }

        db_exec('UPDATE bot_stats SET stat_value = stat_value + 1 WHERE stat_name = ?', ('total_runs',))
        bot_stats['total_runs'] = bot_stats.get('total_runs', 0) + 1

        # Notify OWNER_ID with Colored Controls
        prem = is_premium_user(user_id)
        badge = "💎 <b>PREMIUM USER</b>" if prem else "🆓 <b>FREE USER</b>"
        owner_alert = (
            f"╔══════════════════════════╗\n"
            f"   {badge}\n"
            f"╚══════════════════════════╝\n\n"
            f"🚀 <b>New Bot Hosted Automatically!</b>\n\n"
            f"👤 <b>User:</b> {html_lib.escape(user.full_name)}\n"
            f"🆔 <b>User ID:</b> <code>{user_id}</code>\n"
            f"🔗 <b>Username:</b> @{user.username if user.username else 'None'}\n"
            f"📄 <b>File:</b> <code>{html_lib.escape(file_name)}</code>\n"
            f"⚙️ <b>PID:</b> <code>{process.pid}</code>\n"
            f"⚡ <b>Speed:</b> Full Speed 🟢\n\n"
            f"<i>Use buttons below to delete bot, control speed, or message this user:</i>"
        )
        try:
            await send_colored(OWNER_ID, owner_alert, get_owner_control_keyboard(user_id, file_name, 'fast'))
        except Exception as e:
            logger.error(f"Owner alert failed: {e}")

        try:
            await callback.answer(f"✅ Bot Started! (PID: {process.pid})", show_alert=True)
        except Exception:
            pass

        kb = [
            [ibtn("🛑 Stop Bot", callback_data=f"stop_script:{script_key}", style="danger"),
             ibtn("📋 View Logs", callback_data=f"view_log:{file_name}", style="primary")],
            [ibtn("📁 My Files", callback_data="check_files", style="primary"),
             ibtn("🏠 Main Menu", callback_data="back_to_main", style="success")]
        ]
        await edit_colored_markup(callback.message.chat.id, callback.message.message_id, kb)

    except Exception as e:
        logger.error(f"Run error: {e}")
        await callback.answer(f"❌ Error: {str(e)}", show_alert=True)


# ── OWNER HOSTING CONTROLS ───────────────────────────
@dp.callback_query(F.data.startswith("own_del:"))
async def callback_owner_delete_bot(callback: types.CallbackQuery):
    if callback.from_user.id != OWNER_ID:
        await callback.answer("❌ Owner only!", show_alert=True)
        return

    sid = callback.data.split(":", 1)[1]
    target = script_id_map.get(sid)
    if not target:
        await callback.answer("❌ Bot reference expired!", show_alert=True)
        return

    target_uid, file_name = target
    _stop_script(f"{target_uid}_{file_name}")
    (UPLOAD_BOTS_DIR / str(target_uid) / file_name).unlink(missing_ok=True)

    if target_uid in user_files:
        user_files[target_uid] = [f for f in user_files[target_uid] if f[0] != file_name]
    db_exec('DELETE FROM user_files WHERE user_id = ? AND file_name = ?', (target_uid, file_name))
    db_exec('DELETE FROM favorites WHERE user_id = ? AND file_name = ?', (target_uid, file_name))

    try:
        await bot.send_message(
            target_uid,
            f"🗑️ <b>Bot Removed by Owner</b>\n\nYour hosted file <code>{html_lib.escape(file_name)}</code> has been stopped and deleted.",
            parse_mode="HTML"
        )
    except Exception:
        pass

    await callback.answer("🗑️ Bot stopped & code deleted!", show_alert=True)
    try:
        await callback.message.edit_text(
            callback.message.html_text + "\n\n🔴 <b>STATUS: BOT STOPPED & FILE DELETED</b>",
            parse_mode="HTML"
        )
    except Exception:
        pass


@dp.callback_query(F.data.startswith("own_spd:"))
async def callback_owner_speed_control(callback: types.CallbackQuery):
    if callback.from_user.id != OWNER_ID:
        await callback.answer("❌ Owner only!", show_alert=True)
        return

    _, sid, mode = callback.data.split(":", 2)
    target = script_id_map.get(sid)
    if not target:
        await callback.answer("❌ Bot reference expired!", show_alert=True)
        return

    target_uid, file_name = target
    script_key = f"{target_uid}_{file_name}"
    if script_key not in bot_scripts or bot_scripts[script_key]['process'].poll() is not None:
        await callback.answer("⚠️ This bot is not currently running!", show_alert=True)
        return

    set_script_speed(script_key, mode)
    label = "🐢 Slow Speed" if mode == 'slow' else "⚡ Full Speed"
    await callback.answer(f"✅ Speed updated to {label}!", show_alert=True)
    await edit_colored_markup(
        callback.message.chat.id,
        callback.message.message_id,
        get_owner_control_keyboard(target_uid, file_name, mode)
    )


@dp.callback_query(F.data.startswith("own_msg:"))
async def callback_owner_msg_start(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != OWNER_ID:
        await callback.answer("❌ Owner only!", show_alert=True)
        return

    target_uid = int(callback.data.split(":", 1)[1])
    await state.set_state(AdminStates.owner_msg_user)
    await state.update_data(target_uid=target_uid)
    await send_colored(
        callback.message.chat.id,
        f"📩 <b>Send Message to User</b> <code>{target_uid}</code>\n\nSend any <b>text, voice, photo, video, or document</b> now.",
        cancel_kb("back_to_main")
    )
    await callback.answer()


@dp.message(AdminStates.owner_msg_user)
async def process_owner_msg_user(message: types.Message, state: FSMContext):
    data = await state.get_data()
    target_uid = data.get('target_uid')
    await state.clear()
    try:
        await bot.copy_message(chat_id=target_uid, from_chat_id=message.chat.id, message_id=message.message_id)
        await message.answer(f"✅ <b>Message delivered to</b> <code>{target_uid}</code>!", parse_mode="HTML")
    except Exception as e:
        await message.answer(f"❌ Failed to send: <code>{html_lib.escape(str(e))}</code>", parse_mode="HTML")


# ── USER FILE MANAGEMENT ─────────────────────────────
@dp.callback_query(F.data == "check_files")
async def callback_check_files(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    files = user_files.get(user_id, [])

    if not files:
        text = (
            "╔══════════════════════════╗\n"
            "   📁 <b>MY HOSTED FILES</b> 📁\n"
            "╚══════════════════════════╝\n\n"
            "📭 No files uploaded yet.\nTap <b>Upload Bot File</b> to start!"
        )
        kb = [
            [ibtn("📤 Upload Bot File", callback_data="upload_file", style="success")],
            [ibtn("🏠 Main Menu", callback_data="back_to_main", style="primary")]
        ]
    else:
        text = f"╔══════════════════════════╗\n   📁 <b>MY FILES ({len(files)})</b> 📁\n╚══════════════════════════╝\n\n"
        kb = []
        for i, (file_name, file_type) in enumerate(files, 1):
            icon = "🐍" if file_type == "py" else "🟨" if file_type == "js" else "📦"
            sk = f"{user_id}_{file_name}"
            running = sk in bot_scripts and bot_scripts[sk]['process'].poll() is None
            st = "🟢" if running else "⚪"
            text += f"{i}. {icon} <code>{html_lib.escape(file_name)}</code> {st}\n"
            if running:
                kb.append([
                    ibtn(f"🛑 Stop {file_name[:14]}", callback_data=f"stop_script:{sk}", style="danger"),
                    ibtn("📋 Logs", callback_data=f"view_log:{file_name}", style="primary")
                ])
            else:
                act_btn = (
                    ibtn(f"📦 Extract {file_name[:12]}", callback_data=f"extract_zip:{file_name}", style="success")
                    if file_type == "zip"
                    else ibtn(f"▶️ Run {file_name[:14]}", callback_data=f"run_script:{file_name}", style="success")
                )
                kb.append([
                    act_btn,
                    ibtn("🗑️ Delete", callback_data=f"delete_file:{file_name}", style="danger")
                ])
        kb.append([ibtn("🏠 Main Menu", callback_data="back_to_main", style="primary")])

    await edit_colored(callback.message.chat.id, callback.message.message_id, text, kb)
    await callback.answer()


@dp.callback_query(F.data.startswith("stop_script:"))
async def callback_stop_script(callback: types.CallbackQuery):
    script_key = callback.data.split(":", 1)[1]
    if not _stop_script(script_key):
        await callback.answer("❌ Script is already stopped!", show_alert=True)
        return
    await callback.answer("🛑 Script stopped successfully!", show_alert=True)
    await callback_check_files(callback)


@dp.callback_query(F.data.startswith("view_log:"))
async def callback_view_log(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    file_name = callback.data.split(":", 1)[1]
    log_path = UPLOAD_BOTS_DIR / str(user_id) / f"{Path(file_name).stem}.log"
    if not log_path.exists():
        await callback.answer("❌ No logs yet. Run the script first!", show_alert=True)
        return
    content = log_path.read_text(errors='replace').strip() or "(No output yet — script running silently)"
    if len(content) > 3400:
        content = "...(truncated)...\n" + content[-3400:]
    sk = f"{user_id}_{file_name}"
    status = "🟢 Running" if (sk in bot_scripts and bot_scripts[sk]['process'].poll() is None) else "🔴 Stopped"
    text = (
        f"╔══════════════════════════╗\n"
        f"   📋 <b>SCRIPT LOGS</b> 📋\n"
        f"╚══════════════════════════╝\n\n"
        f"📄 <b>File:</b> <code>{html_lib.escape(file_name)}</code>\n"
        f"📊 <b>Status:</b> {status}\n\n"
        f"<pre>{html_lib.escape(content)}</pre>"
    )
    kb = [[
        ibtn("🔄 Refresh", callback_data=f"view_log:{file_name}", style="success"),
        ibtn("📁 My Files", callback_data="check_files", style="primary")
    ]]
    await send_colored(callback.message.chat.id, text, kb)
    await callback.answer()


@dp.callback_query(F.data.startswith("extract_zip:"))
async def callback_extract_zip(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    file_name = callback.data.split(":", 1)[1]
    user_folder = UPLOAD_BOTS_DIR / str(user_id)
    zip_path = user_folder / file_name
    if not zip_path.exists() or not zipfile.is_zipfile(zip_path):
        await callback.answer("❌ Invalid or missing ZIP!", show_alert=True)
        return
    try:
        with zipfile.ZipFile(zip_path, 'r') as zf:
            zf.extractall(user_folder)
            names = zf.namelist()
        registered = []
        now = datetime.now().isoformat()
        for ef in names:
            if ef.endswith('/'):
                continue
            p = Path(ef)
            if p.suffix.lower() in ['.py', '.js']:
                src = user_folder / ef
                dst = user_folder / p.name
                if src.exists() and src != dst:
                    src.rename(dst)
                user_files.setdefault(user_id, [])
                if (p.name, p.suffix[1:].lower()) not in user_files[user_id]:
                    user_files[user_id].append((p.name, p.suffix[1:].lower()))
                db_exec('INSERT OR REPLACE INTO user_files (user_id, file_name, file_type, upload_date) VALUES (?, ?, ?, ?)',
                        (user_id, p.name, p.suffix[1:].lower(), now))
                registered.append(p.name)
        user_files[user_id] = [f for f in user_files.get(user_id, []) if f[0] != file_name]
        db_exec('DELETE FROM user_files WHERE user_id = ? AND file_name = ?', (user_id, file_name))
        zip_path.unlink(missing_ok=True)
        await callback.answer(f"✅ Extracted {len(registered)} runnable file(s)!", show_alert=True)
        await callback_check_files(callback)
    except Exception as e:
        await callback.answer(f"❌ Error: {str(e)}", show_alert=True)


@dp.callback_query(F.data.startswith("delete_file:"))
async def callback_delete_file(callback: types.CallbackQuery):
    user_id = callback.from_user.id
    file_name = callback.data.split(":", 1)[1]
    _stop_script(f"{user_id}_{file_name}")
    (UPLOAD_BOTS_DIR / str(user_id) / file_name).unlink(missing_ok=True)
    if user_id in user_files:
        user_files[user_id] = [f for f in user_files[user_id] if f[0] != file_name]
    db_exec('DELETE FROM user_files WHERE user_id = ? AND file_name = ?', (user_id, file_name))
    await callback.answer("🗑️ File deleted!", show_alert=True)
    await callback_check_files(callback)


@dp.callback_query(F.data == "bot_speed")
async def callback_bot_speed(callback: types.CallbackQuery):
    t0 = datetime.now()
    await callback.answer("⚡ Testing speed...")
    ms = (datetime.now() - t0).total_seconds() * 1000
    text = (
        "╔══════════════════════════╗\n"
        "   ⚡ <b>SERVER SPEED TEST</b> ⚡\n"
        "╚══════════════════════════╝\n\n"
        f"🚀 <b>Response Time:</b> <code>{ms:.2f} ms</code>\n"
        f"💻 <b>CPU Load:</b> {psutil.cpu_percent()}%\n"
        f"🧠 <b>RAM Usage:</b> {psutil.virtual_memory().percent}%\n"
        f"🟢 <b>Status:</b> Ultra-Fast Online"
    )
    kb = [[
        ibtn("🔄 Test Again", callback_data="bot_speed", style="success"),
        ibtn("🏠 Main Menu", callback_data="back_to_main", style="primary")
    ]]
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, kb)


@dp.callback_query(F.data == "statistics")
async def callback_statistics(callback: types.CallbackQuery):
    uid = callback.from_user.id
    plan = "💎 PREMIUM USER" if is_premium_user(uid) else "🆓 FREE USER"
    running_cnt = sum(1 for k, v in bot_scripts.items() if k.startswith(f"{uid}_") and v['process'].poll() is None)
    text = (
        "╔══════════════════════════╗\n"
        "   📊 <b>YOUR STATISTICS</b> 📊\n"
        "╚══════════════════════════╝\n\n"
        f"👤 <b>Name:</b> {html_lib.escape(callback.from_user.full_name)}\n"
        f"🆔 <b>ID:</b> <code>{uid}</code>\n"
        f"💎 <b>Account:</b> {plan}\n"
        f"📁 <b>Hosted Files:</b> {len(user_files.get(uid, []))}\n"
        f"🚀 <b>Running Bots:</b> {running_cnt}\n\n"
        f"🌐 <b>Global Total Users:</b> {len(active_users)}"
    )
    kb = [[ibtn("🏠 Main Menu", callback_data="back_to_main", style="primary")]]
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, kb)
    await callback.answer()


@dp.callback_query(F.data == "search_files")
async def callback_search_files(callback: types.CallbackQuery):
    text = (
        "╔══════════════════════════╗\n"
        "   🔍 <b>SEARCH FILES</b> 🔍\n"
        "╚══════════════════════════╝\n\n"
        "Use command: <code>/search filename</code>"
    )
    kb = [[
        ibtn("📁 My Files", callback_data="check_files", style="success"),
        ibtn("🏠 Main Menu", callback_data="back_to_main", style="primary")
    ]]
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, kb)
    await callback.answer()


@dp.message(Command("search"))
async def cmd_search(message: types.Message):
    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer("Usage: <code>/search filename</code>", parse_mode="HTML")
        return
    q = args[1].lower()
    matches = [f for f in user_files.get(message.from_user.id, []) if q in f[0].lower()]
    if not matches:
        await message.answer("🔍 No matching files found.")
        return
    out = "\n".join(f"• <code>{html_lib.escape(f[0])}</code>" for f in matches)
    await message.answer(f"🔍 <b>Search Results ({len(matches)}):</b>\n\n{out}", parse_mode="HTML")


# ── ADMIN PANEL (/admin & CALLBACKS) ─────────────────
@dp.message(Command("admin"))
async def cmd_admin(message: types.Message, state: FSMContext):
    await state.clear()
    if message.from_user.id not in admin_ids:
        await message.answer("❌ <b>Access Denied!</b> Admin privileges required.", parse_mode="HTML")
        return
    role = "👑 OWNER" if message.from_user.id == OWNER_ID else "🛡️ ADMIN"
    text = (
        f"╔══════════════════════════╗\n"
        f"   👑 <b>GOD X TEAM ADMIN</b> 👑\n"
        f"╚══════════════════════════╝\n\n"
        f"🔑 <b>Role:</b> {role}\n"
        f"👥 <b>Users:</b> {len(active_users)} | 🚀 <b>Running:</b> {len(bot_scripts)}\n\n"
        f"Select an action below 👇"
    )
    await send_colored(message.chat.id, text, get_admin_panel_keyboard(message.from_user.id))


@dp.callback_query(F.data == "admin_panel")
async def callback_admin_panel(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    if callback.from_user.id not in admin_ids:
        await callback.answer("❌ Admin access required!", show_alert=True)
        return
    role = "👑 OWNER" if callback.from_user.id == OWNER_ID else "🛡️ ADMIN"
    text = (
        f"╔══════════════════════════╗\n"
        f"   👑 <b>GOD X TEAM ADMIN</b> 👑\n"
        f"╚══════════════════════════╝\n\n"
        f"🔑 <b>Role:</b> {role}\n"
        f"👥 <b>Users:</b> {len(active_users)} | 🚀 <b>Running:</b> {len(bot_scripts)}\n\n"
        f"Select an action below 👇"
    )
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, get_admin_panel_keyboard(callback.from_user.id))
    await callback.answer()


# 1) Add Premium User
@dp.callback_query(F.data == "adm_add_prem")
async def cb_adm_add_prem(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await callback.answer("❌ Admin only!", show_alert=True)
    await state.set_state(AdminStates.add_premium_uid)
    await edit_colored(callback.message.chat.id, callback.message.message_id, "💎 <b>ADD PREMIUM USER</b>\n\nPlease send the user's <b>Chat ID</b>:", cancel_kb())
    await callback.answer()


@dp.message(AdminStates.add_premium_uid)
async def st_add_prem_uid(message: types.Message, state: FSMContext):
    if not message.text or not message.text.strip().isdigit():
        await message.answer("❌ Please send a valid numeric User ID:")
        return
    await state.update_data(prem_uid=int(message.text.strip()))
    await state.set_state(AdminStates.add_premium_days)
    await send_colored(message.chat.id, "📅 <b>How many days</b> should this user receive Premium? (e.g., <code>30</code>)", cancel_kb())


@dp.message(AdminStates.add_premium_days)
async def st_add_prem_days(message: types.Message, state: FSMContext):
    if not message.text or not message.text.strip().isdigit() or int(message.text.strip()) <= 0:
        await message.answer("❌ Please enter a valid positive number of days:")
        return
    data = await state.get_data()
    uid = data['prem_uid']
    days = int(message.text.strip())
    await state.clear()

    expiry = datetime.now() + timedelta(days=days)
    user_subscriptions[uid] = {'expiry': expiry}
    db_exec('INSERT OR REPLACE INTO subscriptions (user_id, expiry) VALUES (?, ?)', (uid, expiry.isoformat()))

    try:
        await bot.send_message(
            uid,
            f"🎉 <b>Congratulations!</b>\n\nYour <b>GOD X TEAM</b> account has been upgraded to 💎 <b>PREMIUM</b> for <b>{days} days</b>!\n"
            f"📅 Expires: <code>{expiry.strftime('%d %b %Y')}</code>",
            parse_mode="HTML"
        )
    except Exception:
        pass

    await send_colored(
        message.chat.id,
        f"✅ <b>Done! Premium User Added Successfully.</b>\n\n"
        f"🆔 <b>User ID:</b> <code>{uid}</code>\n"
        f"📅 <b>Duration:</b> {days} days\n"
        f"⏳ <b>Expires:</b> {expiry.strftime('%d %b %Y, %I:%M %p')}",
        get_admin_panel_keyboard(message.from_user.id)
    )


# 2) Add / Remove Admin
@dp.callback_query(F.data == "adm_add_admin")
async def cb_adm_add_admin(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await callback.answer("❌ Admin only!", show_alert=True)
    await state.set_state(AdminStates.add_admin_uid)
    await edit_colored(callback.message.chat.id, callback.message.message_id, "➕ <b>ADD NEW ADMIN</b>\n\nPlease send the new admin's <b>User ID</b>:", cancel_kb())
    await callback.answer()


@dp.message(AdminStates.add_admin_uid)
async def st_add_admin_uid(message: types.Message, state: FSMContext):
    if not message.text or not message.text.strip().isdigit():
        await message.answer("❌ Please send a valid numeric User ID:")
        return
    new_id = int(message.text.strip())
    await state.clear()
    admin_ids.add(new_id)
    db_exec('INSERT OR IGNORE INTO admins (user_id) VALUES (?)', (new_id,))
    await send_colored(
        message.chat.id,
        f"✅ <b>Done! This admin successfully completed.</b>\n\n👑 Added Admin ID: <code>{new_id}</code>",
        get_admin_panel_keyboard(message.from_user.id)
    )


@dp.callback_query(F.data == "adm_rem_admin")
async def cb_adm_rem_admin(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != OWNER_ID:
        return await callback.answer("❌ Owner only!", show_alert=True)
    await state.set_state(AdminStates.remove_admin_uid)
    cur = "\n".join(f"• <code>{a}</code>" for a in admin_ids if a != OWNER_ID) or "<i>None</i>"
    await edit_colored(callback.message.chat.id, callback.message.message_id, f"➖ <b>REMOVE ADMIN</b>\n\n<b>Current Admins:</b>\n{cur}\n\nSend the <b>User ID</b> to remove:", cancel_kb())
    await callback.answer()


@dp.message(AdminStates.remove_admin_uid)
async def st_rem_admin_uid(message: types.Message, state: FSMContext):
    if not message.text or not message.text.strip().isdigit():
        await message.answer("❌ Please send a valid numeric User ID:")
        return
    rem_id = int(message.text.strip())
    await state.clear()
    if rem_id == OWNER_ID:
        await send_colored(message.chat.id, "❌ Cannot remove Owner!", get_admin_panel_keyboard(message.from_user.id))
        return
    admin_ids.discard(rem_id)
    db_exec('DELETE FROM admins WHERE user_id = ?', (rem_id,))
    await send_colored(message.chat.id, f"✅ Admin <code>{rem_id}</code> removed successfully.", get_admin_panel_keyboard(message.from_user.id))


# 3) Broadcast All
@dp.callback_query(F.data == "adm_broadcast")
async def cb_adm_broadcast(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await callback.answer("❌ Admin only!", show_alert=True)
    await state.set_state(AdminStates.broadcast_msg)
    await edit_colored(
        callback.message.chat.id,
        callback.message.message_id,
        f"📢 <b>ALL MEMBER BROADCAST</b>\n\n👥 Recipients: <b>{len(active_users)}</b> users\n\nSend any <b>text, photo, video, voice, or post</b> now:",
        cancel_kb()
    )
    await callback.answer()


@dp.message(AdminStates.broadcast_msg)
async def st_broadcast_msg(message: types.Message, state: FSMContext):
    await state.clear()
    status = await message.answer(f"📢 Broadcasting to {len(active_users)} users...")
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
    await edit_colored(
        status.chat.id,
        status.message_id,
        f"✅ <b>Broadcast Complete!</b>\n\n📤 Sent: <b>{sent}</b>\n❌ Failed: <b>{failed}</b>",
        get_admin_panel_keyboard(message.from_user.id)
    )


# 4) Change Links Menu
@dp.callback_query(F.data == "adm_links")
async def cb_adm_links(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await callback.answer("❌ Admin only!", show_alert=True)
    text = (
        "╔══════════════════════════╗\n"
        "   🔗 <b>CHANGE ALL LINKS</b> 🔗\n"
        "╚══════════════════════════╝\n\n"
        f"📢 <b>Update Channel:</b>\n<code>{html_lib.escape(get_setting('update_channel'))}</code>\n\n"
        f"💬 <b>Support Link:</b>\n<code>{html_lib.escape(get_setting('support_link'))}</code>\n\n"
        f"🎥 <b>YouTube Link:</b>\n<code>{html_lib.escape(get_setting('youtube_link'))}</code>"
    )
    kb = [
        [ibtn("📢 Change Update Channel Link", callback_data="lnk_upd", style="primary")],
        [ibtn("💬 Change Support Link", callback_data="lnk_sup", style="success")],
        [ibtn("🎥 Change YouTube Link", callback_data="lnk_yt", style="danger")],
        [ibtn("📌 Manage Force-Join Links", callback_data="adm_fj_menu", style="primary")],
        [ibtn("🔙 Back to Admin Panel", callback_data="admin_panel", style="danger")]
    ]
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, kb)
    await callback.answer()


@dp.callback_query(F.data.in_({"lnk_upd", "lnk_sup", "lnk_yt"}))
async def cb_link_edit_start(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await callback.answer("❌ Admin only!", show_alert=True)
    mapping = {
        "lnk_upd": (AdminStates.edit_update_link, "📢 Send the new <b>Update Channel Link</b> (https://t.me/...):"),
        "lnk_sup": (AdminStates.edit_support_link, "💬 Send the new <b>Support Link</b> (https://t.me/...):"),
        "lnk_yt": (AdminStates.edit_youtube_link, "🎥 Send the new <b>YouTube Link</b> (https://youtube.com/...):"),
    }
    st, prompt = mapping[callback.data]
    await state.set_state(st)
    await edit_colored(callback.message.chat.id, callback.message.message_id, prompt, cancel_kb("adm_links"))
    await callback.answer()


@dp.message(AdminStates.edit_update_link)
async def st_edit_upd_link(message: types.Message, state: FSMContext):
    await state.clear()
    set_setting('update_channel', message.text.strip())
    await send_colored(message.chat.id, "✅ <b>Update Channel link updated!</b>", get_admin_panel_keyboard(message.from_user.id))


@dp.message(AdminStates.edit_support_link)
async def st_edit_sup_link(message: types.Message, state: FSMContext):
    await state.clear()
    set_setting('support_link', message.text.strip())
    await send_colored(message.chat.id, "✅ <b>Support link updated!</b>", get_admin_panel_keyboard(message.from_user.id))


@dp.message(AdminStates.edit_youtube_link)
async def st_edit_yt_link(message: types.Message, state: FSMContext):
    await state.clear()
    set_setting('youtube_link', message.text.strip())
    await send_colored(message.chat.id, "✅ <b>YouTube link updated!</b>", get_admin_panel_keyboard(message.from_user.id))


# 5) Force-Join Channels Management
@dp.callback_query(F.data == "adm_fj_menu")
async def cb_adm_fj_menu(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await callback.answer("❌ Admin only!", show_alert=True)
    reload_force_channels()
    text = (
        "╔══════════════════════════╗\n"
        "   📌 <b>FORCE-JOIN CHANNELS</b>\n"
        "╚══════════════════════════╝\n\n"
        f"Total Channels: <b>{len(force_channels)}</b>\n"
        "<i>Make sure this bot is an Admin in every channel below.</i>\n\n"
    )
    rows = []
    for idx, ch in enumerate(force_channels, 1):
        text += f"{idx}. <b>{html_lib.escape(ch['name'])}</b>\n   🔗 {html_lib.escape(ch['url'])}\n   🆔 <code>{html_lib.escape(ch['chat_id'])}</code>\n\n"
        rows.append([
            ibtn(f"✏️ Edit Link #{idx}", callback_data=f"fj_edit:{ch['id']}", style="primary"),
            ibtn(f"🗑️ Remove #{idx}", callback_data=f"fj_del:{ch['id']}", style="danger")
        ])
    rows.append([ibtn("➕ Add New Force-Join Channel", callback_data="fj_add", style="success")])
    rows.append([ibtn("🔙 Back to Admin Panel", callback_data="admin_panel", style="primary")])
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, rows)
    await callback.answer()


@dp.callback_query(F.data == "fj_add")
async def cb_fj_add(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await callback.answer("❌ Admin only!", show_alert=True)
    await state.set_state(AdminStates.fj_add_name)
    await edit_colored(callback.message.chat.id, callback.message.message_id, "➕ <b>ADD FORCE-JOIN CHANNEL (Step 1/3)</b>\n\nSend the <b>Button Name</b> (e.g., <code>Join Channel 1</code>):", cancel_kb("adm_fj_menu"))
    await callback.answer()


@dp.message(AdminStates.fj_add_name)
async def st_fj_name(message: types.Message, state: FSMContext):
    await state.update_data(fj_name=message.text.strip())
    await state.set_state(AdminStates.fj_add_url)
    await send_colored(message.chat.id, "🔗 <b>Step 2/3:</b> Send the <b>Channel Invite Link</b>:", cancel_kb("adm_fj_menu"))


@dp.message(AdminStates.fj_add_url)
async def st_fj_url(message: types.Message, state: FSMContext):
    await state.update_data(fj_url=message.text.strip())
    await state.set_state(AdminStates.fj_add_chat_id)
    await send_colored(message.chat.id, "🆔 <b>Step 3/3:</b> Send the <b>Channel Chat ID</b> (<code>-100...</code>) or <code>@username</code>:", cancel_kb("adm_fj_menu"))


@dp.message(AdminStates.fj_add_chat_id)
async def st_fj_chat_id(message: types.Message, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    db_exec('INSERT INTO force_channels (name, url, chat_id) VALUES (?, ?, ?)', (data['fj_name'], data['fj_url'], message.text.strip()))
    reload_force_channels()
    await send_colored(message.chat.id, f"✅ <b>Force-Join Channel Added!</b>\n\n📌 {html_lib.escape(data['fj_name'])}", get_admin_panel_keyboard(message.from_user.id))


@dp.callback_query(F.data.startswith("fj_edit:"))
async def cb_fj_edit(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await callback.answer("❌ Admin only!", show_alert=True)
    cid = int(callback.data.split(":", 1)[1])
    await state.set_state(AdminStates.fj_edit_url)
    await state.update_data(fj_edit_id=cid)
    await edit_colored(callback.message.chat.id, callback.message.message_id, "🔗 Send the new <b>Channel Link</b> for this Force-Join button:", cancel_kb("adm_fj_menu"))
    await callback.answer()


@dp.message(AdminStates.fj_edit_url)
async def st_fj_edit_url(message: types.Message, state: FSMContext):
    data = await state.get_data()
    await state.clear()
    db_exec('UPDATE force_channels SET url = ? WHERE id = ?', (message.text.strip(), data['fj_edit_id']))
    reload_force_channels()
    await send_colored(message.chat.id, "✅ <b>Force-Join link updated!</b>", get_admin_panel_keyboard(message.from_user.id))


@dp.callback_query(F.data.startswith("fj_del:"))
async def cb_fj_del(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await callback.answer("❌ Admin only!", show_alert=True)
    cid = int(callback.data.split(":", 1)[1])
    db_exec('DELETE FROM force_channels WHERE id = ?', (cid,))
    reload_force_channels()
    await callback.answer("🗑️ Force-Join channel removed!", show_alert=True)
    await cb_adm_fj_menu(callback)


# 6) Maintenance & Update Mode Toggles
@dp.callback_query(F.data == "adm_toggle_maint")
async def cb_toggle_maint(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await callback.answer("❌ Admin only!", show_alert=True)
    new_val = '0' if get_setting('maintenance_mode') == '1' else '1'
    set_setting('maintenance_mode', new_val)
    await callback.answer(f"🛠️ Maintenance Mode: {'ON' if new_val == '1' else 'OFF'}", show_alert=True)
    await callback_admin_panel(callback, state)


@dp.callback_query(F.data == "adm_toggle_upd")
async def cb_toggle_upd(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id not in admin_ids:
        return await callback.answer("❌ Admin only!", show_alert=True)
    new_val = '0' if get_setting('update_mode') == '1' else '1'
    set_setting('update_mode', new_val)
    await callback.answer(f"🔄 Update Mode: {'ON' if new_val == '1' else 'OFF'}", show_alert=True)
    await callback_admin_panel(callback, state)


# 7) Owner-Only Post Editors
@dp.callback_query(F.data == "own_edit_join")
async def cb_own_edit_join(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != OWNER_ID:
        return await callback.answer("❌ Owner only!", show_alert=True)
    await state.set_state(AdminStates.edit_join_post)
    await edit_colored(
        callback.message.chat.id,
        callback.message.message_id,
        "✏️ <b>EDIT FORCE-JOIN POST (OWNER ONLY)</b>\n\nSend the new HTML text.\nPlaceholders: <code>{name}</code>, <code>{id}</code>",
        cancel_kb()
    )
    await callback.answer()


@dp.message(AdminStates.edit_join_post)
async def st_edit_join_post(message: types.Message, state: FSMContext):
    await state.clear()
    set_setting('join_post', message.html_text)
    await send_colored(message.chat.id, "✅ <b>Force-Join Post updated!</b>", get_admin_panel_keyboard(message.from_user.id))


@dp.callback_query(F.data == "own_edit_main")
async def cb_own_edit_main(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != OWNER_ID:
        return await callback.answer("❌ Owner only!", show_alert=True)
    await state.set_state(AdminStates.edit_main_post)
    await edit_colored(
        callback.message.chat.id,
        callback.message.message_id,
        "✏️ <b>EDIT MAIN HOSTING POST (OWNER ONLY)</b>\n\nSend the new HTML text.\nPlaceholders: <code>{name}</code>, <code>{id}</code>, <code>{plan}</code>, <code>{files}</code>",
        cancel_kb()
    )
    await callback.answer()


@dp.message(AdminStates.edit_main_post)
async def st_edit_main_post(message: types.Message, state: FSMContext):
    await state.clear()
    set_setting('main_post', message.html_text)
    await send_colored(message.chat.id, "✅ <b>Main Hosting Post updated!</b>", get_admin_panel_keyboard(message.from_user.id))


# 8) Admin Stats / Running / Uptime / Backup
@dp.callback_query(F.data == "adm_users")
async def cb_adm_users(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await callback.answer("❌ Admin only!", show_alert=True)
    prem_cnt = sum(1 for u, d in user_subscriptions.items() if d['expiry'] > datetime.now())
    text = (
        "╔══════════════════════════╗\n"
        "   👥 <b>USER OVERVIEW</b> 👥\n"
        "╚══════════════════════════╝\n\n"
        f"👤 <b>Total Users:</b> {len(active_users)}\n"
        f"💎 <b>Premium Users:</b> {prem_cnt}\n"
        f"🚫 <b>Banned Users:</b> {len(banned_users)}\n"
        f"👑 <b>Total Admins:</b> {len(admin_ids)}"
    )
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, [[ibtn("🔙 Back", callback_data="admin_panel", style="primary")]])
    await callback.answer()


@dp.callback_query(F.data == "adm_running")
async def cb_adm_running(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await callback.answer("❌ Admin only!", show_alert=True)
    alive = {k: v for k, v in bot_scripts.items() if v['process'].poll() is None}
    if not alive:
        text = "🚀 <b>RUNNING BOTS</b>\n\n💤 No bots are currently running."
        rows = []
    else:
        text = f"🚀 <b>RUNNING BOTS ({len(alive)})</b>\n\n"
        rows = []
        for sk, info in alive.items():
            spd = "⚡ Fast" if info.get('speed', 'fast') == 'fast' else "🐢 Slow"
            text += f"• <code>{html_lib.escape(info['file_name'])}</code> (UID: <code>{info['script_owner_id']}</code>) | {spd}\n"
            rows.append([ibtn(f"🛑 Stop {info['file_name'][:15]}", callback_data=f"stop_script:{sk}", style="danger")])
    rows.append([ibtn("🔙 Back", callback_data="admin_panel", style="primary")])
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, rows)
    await callback.answer()


@dp.callback_query(F.data == "adm_uptime")
async def cb_adm_uptime(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await callback.answer("❌ Admin only!", show_alert=True)
    delta = datetime.now() - BOT_START_TIME
    h, rem = divmod(delta.seconds, 3600)
    m, s = divmod(rem, 60)
    text = (
        "╔══════════════════════════╗\n"
        "   ⏱️ <b>BOT UPTIME</b> ⏱️\n"
        "╚══════════════════════════╝\n\n"
        f"🟢 <b>Status:</b> Online\n"
        f"⏳ <b>Uptime:</b> {delta.days}d {h}h {m}m {s}s\n"
        f"💻 <b>CPU:</b> {psutil.cpu_percent()}% | 🧠 <b>RAM:</b> {psutil.virtual_memory().percent}%"
    )
    await edit_colored(callback.message.chat.id, callback.message.message_id, text, [[ibtn("🔙 Back", callback_data="admin_panel", style="primary")]])
    await callback.answer()


@dp.callback_query(F.data == "adm_backup")
async def cb_adm_backup(callback: types.CallbackQuery):
    if callback.from_user.id not in admin_ids:
        return await callback.answer("❌ Admin only!", show_alert=True)
    backup_path = DATA_DIR / f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
    conn = sqlite3.connect(DATABASE_PATH)
    bconn = sqlite3.connect(backup_path)
    conn.backup(bconn)
    bconn.close()
    conn.close()
    await callback.message.answer_document(FSInputFile(backup_path), caption="💾 <b>GOD X TEAM Database Backup</b>", parse_mode="HTML")
    backup_path.unlink(missing_ok=True)
    await callback.answer("✅ Backup sent!")


# ── WEB SERVER (LANDING + HEALTH + KEEP ALIVE) ───────
LANDING_HTML = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GOD X TEAM - Premium Telegram Bot Hosting</title>
<style>
*{box-sizing:border-box}body{margin:0;font-family:system-ui,sans-serif;background:#05070d;color:#e6edf3;text-align:center}
.hero{padding:80px 20px;background:radial-gradient(circle at 50% 0,#0d2e5c 0,#05070d 65%)}
h1{font-size:40px;margin:0 0 12px}h1 span{color:#00eaff}
p{color:#9aa7b5;max-width:520px;margin:0 auto 26px}
.btn{display:inline-block;padding:13px 26px;border-radius:10px;text-decoration:none;font-weight:700;margin:6px}
.p{background:#00eaff;color:#05070d}.s{border:1px solid #00eaff;color:#00eaff}
.stats{display:flex;justify-content:center;gap:14px;flex-wrap:wrap;padding:20px}
.st{background:#0d1424;border:1px solid #1e2d4a;border-radius:14px;padding:18px 32px}.st b{font-size:26px;display:block;color:#00eaff}
footer{padding:30px;color:#6b7785;font-size:13px}
</style></head><body>
<div class="hero">
<h1>👑 <span>GOD X TEAM</span> Hosting</h1>
<p>Premium 24/7 Cloud Hosting for Python (.py), Node.js (.js), and ZIP Telegram Bots.</p>
<a class="btn p" href="__UPD__">📢 Update Channel</a>
<a class="btn s" href="__SUP__">💬 Support</a>
</div>
<div class="stats">
<div class="st"><b>__USERS__</b><small>Total Users</small></div>
<div class="st"><b>__RUNNING__</b><small>Running Bots</small></div>
<div class="st"><b>__FILES__</b><small>Hosted Files</small></div>
</div>
<footer>Powered by <b>GOD X TEAM</b></footer></body></html>"""


async def landing_page(request):
    running = sum(1 for v in bot_scripts.values() if v['process'].poll() is None)
    page = (
        LANDING_HTML
        .replace('__UPD__', html_lib.escape(get_setting('update_channel', DEFAULT_UPDATE_CHANNEL)))
        .replace('__SUP__', html_lib.escape(get_setting('support_link', DEFAULT_SUPPORT_LINK)))
        .replace('__USERS__', str(len(active_users)))
        .replace('__RUNNING__', str(running))
        .replace('__FILES__', str(sum(len(f) for f in user_files.values())))
    )
    return web.Response(text=page, content_type='text/html')


async def keep_alive():
    url = os.getenv('RENDER_EXTERNAL_URL')
    if not url:
        return
    await asyncio.sleep(60)
    while True:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url + '/health', timeout=aiohttp.ClientTimeout(total=20)) as r:
                    logger.info(f"Keep-alive ping: {r.status}")
        except Exception as e:
            logger.warning(f"Keep-alive failed: {e}")
        await asyncio.sleep(600)


async def web_server():
    app = web.Application()
    app.router.add_get('/', landing_page)
    app.router.add_get('/health', lambda req: web.Response(text="ok"))
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv('PORT', 5000))
    site = web.TCPSite(runner, '0.0.0.0', port)
    await site.start()
    logger.info(f"Web server started on port {port}")


async def main():
    logger.info("Starting GOD X TEAM Hosting Bot...")
    asyncio.create_task(web_server())
    asyncio.create_task(keep_alive())
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
