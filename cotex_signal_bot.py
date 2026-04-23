"""
╔══════════════════════════════════════════╗
║      COTEX AI SIGNAL BOT - PREMIUM       ║
║   python-telegram-bot v20+ | SQLite DB   ║
╚══════════════════════════════════════════╝

📦 প্রয়োজনীয় লাইব্রেরি ইনস্টল:
    pip install python-telegram-bot==20.7 aiohttp

▶️ রান করতে:
    python cotex_signal_bot.py
"""

# ─── Standard Library ───────────────────────────────────────────────────────
import asyncio
import sqlite3
import random
import string
import logging
from datetime import datetime

# ─── Third-party ────────────────────────────────────────────────────────────
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ConversationHandler,
    filters,
    ContextTypes,
)

# ════════════════════════════════════════════════════════════════════════════
#  ⚙️  CONFIGURATION  —  শুধু এখানে পরিবর্তন করুন
# ════════════════════════════════════════════════════════════════════════════
BOT_TOKEN   = "8539060773:AAFzW8jbGdNK-QSteS4GT-C89HX5g04mkSQ"
ADMIN_ID    = 7596820363
CHANNEL_URL = "https://t.me/shuvo_bhai11"   # ← আপনার চ্যানেল লিংক
DB_PATH     = "cotex_bot.db"
# ════════════════════════════════════════════════════════════════════════════

# ─── Logging ────────────────────────────────────────────────────────────────
logging.basicConfig(
    format="%(asctime)s │ %(levelname)s │ %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ─── Conversation States ────────────────────────────────────────────────────
WAIT_PASSWORD, WAIT_SCREENSHOT = range(2)

# ─── Admin States ───────────────────────────────────────────────────────────
ADMIN_ADD_PASSWORD, ADMIN_DELETE_PASSWORD = range(2, 4)


# ════════════════════════════════════════════════════════════════════════════
#  🗄️  DATABASE LAYER
# ════════════════════════════════════════════════════════════════════════════

def db_connect() -> sqlite3.Connection:
    """Thread-safe SQLite connection."""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def db_init() -> None:
    """Create tables if they don't exist."""
    with db_connect() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS passwords (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                password   TEXT    UNIQUE NOT NULL,
                user_id    INTEGER DEFAULT NULL,
                username   TEXT    DEFAULT NULL,
                used_at    TEXT    DEFAULT NULL,
                is_active  INTEGER DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS users (
                user_id    INTEGER PRIMARY KEY,
                username   TEXT,
                first_name TEXT,
                joined_at  TEXT
            );
        """)
    logger.info("✅ Database initialised → %s", DB_PATH)


# ── Password helpers ─────────────────────────────────────────────────────────

def pw_create(password: str) -> bool:
    try:
        with db_connect() as conn:
            conn.execute(
                "INSERT INTO passwords (password) VALUES (?)", (password,)
            )
        return True
    except sqlite3.IntegrityError:
        return False  # duplicate


def pw_validate(password: str, user_id: int, username: str | None) -> str:
    """
    Returns:
        'ok'       – valid & now bound to this user
        'already'  – already bound to *this* user (allow re-use)
        'taken'    – bound to another user
        'invalid'  – wrong password / deleted
    """
    with db_connect() as conn:
        row = conn.execute(
            "SELECT * FROM passwords WHERE password=? AND is_active=1",
            (password,),
        ).fetchone()

        if not row:
            return "invalid"

        if row["user_id"] is None:
            # First time use — bind
            conn.execute(
                """UPDATE passwords
                   SET user_id=?, username=?, used_at=?
                   WHERE password=?""",
                (user_id, username, datetime.now().isoformat(), password),
            )
            return "ok"

        if row["user_id"] == user_id:
            return "already"

        return "taken"


def pw_check_user(user_id: int) -> bool:
    """Check if a user already has an active bound password."""
    with db_connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM passwords WHERE user_id=? AND is_active=1",
            (user_id,),
        ).fetchone()
    return row is not None


def pw_list_all() -> list:
    with db_connect() as conn:
        return conn.execute(
            "SELECT password, user_id, username, used_at, is_active FROM passwords ORDER BY id DESC"
        ).fetchall()


def pw_delete(password: str) -> bool:
    with db_connect() as conn:
        cur = conn.execute(
            "UPDATE passwords SET is_active=0 WHERE password=?", (password,)
        )
    return cur.rowcount > 0


def pw_generate(length: int = 8) -> str:
    chars = string.ascii_letters + string.digits
    return "".join(random.choices(chars, k=length))


# ─── User helpers ────────────────────────────────────────────────────────────

def user_save(user_id: int, username: str | None, first_name: str | None) -> None:
    with db_connect() as conn:
        conn.execute(
            """INSERT INTO users (user_id, username, first_name, joined_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(user_id) DO UPDATE SET username=excluded.username""",
            (user_id, username, first_name, datetime.now().isoformat()),
        )


# ════════════════════════════════════════════════════════════════════════════
#  🎨  UI HELPERS
# ════════════════════════════════════════════════════════════════════════════

def main_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🔐 সিগন্যাল নাও", callback_data="signal")],
        [
            InlineKeyboardButton("📢 চ্যানেলে জয়েন করো", url=CHANNEL_URL),
            InlineKeyboardButton("ℹ️ সাহায্য",            callback_data="help"),
        ],
    ])


def cancel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("❌ বাতিল করো", callback_data="cancel")]
    ])


WELCOME_TEXT = (
    "🔥 *COTEX AI SIGNAL BOT* 🔥\n"
    "━━━━━━━━━━━━━━━━━━\n"
    "📊 স্ক্রিনশট দিয়ে ইনস্ট্যান্ট BUY / SELL সিগন্যাল নাও\n"
    "🔐 শুধুমাত্র পাসওয়ার্ড ইউজারদের জন্য\n"
    "⚠️ ট্রেডিংয়ে ঝুঁকি আছে\n"
    "━━━━━━━━━━━━━━━━━━"
)

HELP_TEXT = (
    "📖 *ব্যবহারের নিয়ম*\n"
    "━━━━━━━━━━━━━━━━━━\n\n"
    "1️⃣  /start দিয়ে বট শুরু করুন\n"
    "2️⃣  *🔐 সিগন্যাল নাও* বাটনে ক্লিক করুন\n"
    "3️⃣  আপনার পাসওয়ার্ড দিন\n"
    "4️⃣  চার্টের স্ক্রিনশট পাঠান\n"
    "5️⃣  AI সিগন্যাল পান ✅\n\n"
    "━━━━━━━━━━━━━━━━━━\n"
    "🟢 = BUY সিগন্যাল\n"
    "🔴 = SELL সিগন্যাল\n"
    "━━━━━━━━━━━━━━━━━━\n\n"
    "❓ সমস্যা হলে অ্যাডমিনের সাথে যোগাযোগ করুন।"
)


def signal_result(signal: str) -> str:
    emoji = "🟢" if signal == "BUY" else "🔴"
    return (
        "━━━━━━━━━━━━━━━\n"
        "📊 *সিগন্যাল রেজাল্ট*\n"
        "━━━━━━━━━━━━━━━\n"
        f"📈 সিগন্যাল: {emoji}\n"
        "⚡ স্ট্যাটাস: ACTIVE\n"
        "━━━━━━━━━━━━━━━"
    )


def admin_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ নতুন পাসওয়ার্ড তৈরি করো", callback_data="adm_add")],
        [InlineKeyboardButton("📋 সব পাসওয়ার্ড দেখো",        callback_data="adm_list")],
        [InlineKeyboardButton("❌ পাসওয়ার্ড ডিলিট করো",      callback_data="adm_del")],
    ])


# ════════════════════════════════════════════════════════════════════════════
#  🤖  BOT HANDLERS
# ════════════════════════════════════════════════════════════════════════════

# ── /start ───────────────────────────────────────────────────────────────────

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    user_save(user.id, user.username, user.first_name)
    await update.message.reply_text(
        WELCOME_TEXT,
        parse_mode="Markdown",
        reply_markup=main_keyboard(),
    )


# ── Inline button router ─────────────────────────────────────────────────────

async def button_router(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "help":
        await query.message.reply_text(HELP_TEXT, parse_mode="Markdown")
        return ConversationHandler.END

    if data == "cancel":
        await query.message.reply_text(
            "✅ বাতিল করা হয়েছে।", reply_markup=main_keyboard()
        )
        return ConversationHandler.END

    if data == "signal":
        user_id = query.from_user.id
        # If user already has valid password skip password step
        if pw_check_user(user_id):
            await query.message.reply_text(
                "📸 *আপনার চার্টের স্ক্রিনশট পাঠান*\n\n"
                "_স্ক্রিনশট পাঠালেই সিগন্যাল পাবেন।_",
                parse_mode="Markdown",
                reply_markup=cancel_keyboard(),
            )
            return WAIT_SCREENSHOT
        else:
            await query.message.reply_text(
                "🔑 *আপনার পাসওয়ার্ড দিন*",
                parse_mode="Markdown",
                reply_markup=cancel_keyboard(),
            )
            return WAIT_PASSWORD

    return ConversationHandler.END


# ── Password step ────────────────────────────────────────────────────────────

async def receive_password(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    user    = update.effective_user
    entered = update.message.text.strip()

    result = pw_validate(entered, user.id, user.username)

    if result in ("ok", "already"):
        await update.message.reply_text(
            "✅ *পাসওয়ার্ড সঠিক!*\n\n"
            "📸 *এখন আপনার চার্টের স্ক্রিনশট পাঠান*",
            parse_mode="Markdown",
            reply_markup=cancel_keyboard(),
        )
        return WAIT_SCREENSHOT

    if result == "taken":
        await update.message.reply_text(
            "❌ *এই পাসওয়ার্ড অন্য কেউ ব্যবহার করছে।*\n"
            "অ্যাডমিনের কাছ থেকে নতুন পাসওয়ার্ড নিন।",
            parse_mode="Markdown",
            reply_markup=main_keyboard(),
        )
    else:
        await update.message.reply_text(
            "❌ *ভুল পাসওয়ার্ড।*\n"
            "সঠিক পাসওয়ার্ড দিন অথবা অ্যাডমিনের সাথে যোগাযোগ করুন।",
            parse_mode="Markdown",
            reply_markup=main_keyboard(),
        )

    return ConversationHandler.END


# ── Screenshot step ──────────────────────────────────────────────────────────

async def receive_screenshot(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user

    # Verify user still has active password
    if not pw_check_user(user.id):
        await update.message.reply_text(
            "🚫 *আপনার অ্যাক্সেস বাতিল হয়ে গেছে।*\n"
            "অ্যাডমিনের সাথে যোগাযোগ করুন।",
            parse_mode="Markdown",
            reply_markup=main_keyboard(),
        )
        return ConversationHandler.END

    # Must be a photo
    if not update.message.photo:
        await update.message.reply_text(
            "⚠️ *দয়া করে শুধু স্ক্রিনশট (ছবি) পাঠান।*",
            parse_mode="Markdown",
        )
        return WAIT_SCREENSHOT

    analyzing_msg = await update.message.reply_text("⏳ *এনালাইসিস হচ্ছে...*", parse_mode="Markdown")

    # Simulate AI processing delay
    await asyncio.sleep(2)

    # Generate signal (50/50 random — replace with real logic if needed)
    signal = random.choice(["BUY", "SELL"])

    await analyzing_msg.delete()
    await update.message.reply_text(
        signal_result(signal),
        parse_mode="Markdown",
        reply_markup=main_keyboard(),
    )

    return ConversationHandler.END


# ── Fallback for non-photo in screenshot state ────────────────────────────────

async def non_photo_in_screenshot(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text(
        "⚠️ *দয়া করে শুধু স্ক্রিনশট (ছবি) পাঠান।*",
        parse_mode="Markdown",
        reply_markup=cancel_keyboard(),
    )
    return WAIT_SCREENSHOT


# ════════════════════════════════════════════════════════════════════════════
#  🛡️  ADMIN HANDLERS
# ════════════════════════════════════════════════════════════════════════════

def is_admin(user_id: int) -> bool:
    return user_id == ADMIN_ID


async def cmd_admin(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("🚫 আপনার এই কমান্ডে অ্যাক্সেস নেই।")
        return

    await update.message.reply_text(
        "🛡️ *Admin Panel*\n━━━━━━━━━━━━━━━",
        parse_mode="Markdown",
        reply_markup=admin_menu_keyboard(),
    )


async def admin_button_router(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if not is_admin(query.from_user.id):
        await query.answer("🚫 অ্যাক্সেস নেই!", show_alert=True)
        return ConversationHandler.END

    await query.answer()
    data = query.data

    if data == "adm_list":
        rows = pw_list_all()
        if not rows:
            await query.message.reply_text("📭 কোনো পাসওয়ার্ড নেই।")
        else:
            lines = ["📋 *সব পাসওয়ার্ড লিস্ট*\n━━━━━━━━━━━━━━━"]
            for r in rows:
                status  = "✅ Active" if r["is_active"] else "❌ Deleted"
                bound   = f"@{r['username']} ({r['user_id']})" if r["user_id"] else "— (unused)"
                lines.append(f"`{r['password']}` │ {status} │ {bound}")
            await query.message.reply_text(
                "\n".join(lines), parse_mode="Markdown"
            )
        return ConversationHandler.END

    if data == "adm_add":
        await query.message.reply_text(
            "➕ *নতুন পাসওয়ার্ড লিখুন*\n\n"
            "_অথবা_ `/gen` _পাঠালে অটো-জেনারেট হবে।_",
            parse_mode="Markdown",
        )
        return ADMIN_ADD_PASSWORD

    if data == "adm_del":
        await query.message.reply_text(
            "❌ *যে পাসওয়ার্ড ডিলিট করতে চান সেটি লিখুন:*",
            parse_mode="Markdown",
        )
        return ADMIN_DELETE_PASSWORD

    return ConversationHandler.END


async def admin_add_password(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    password = pw_generate() if text == "/gen" else text

    if pw_create(password):
        await update.message.reply_text(
            f"✅ পাসওয়ার্ড তৈরি হয়েছে:\n`{password}`",
            parse_mode="Markdown",
            reply_markup=admin_menu_keyboard(),
        )
    else:
        await update.message.reply_text(
            f"⚠️ `{password}` — এই পাসওয়ার্ড আগে থেকেই আছে।",
            parse_mode="Markdown",
            reply_markup=admin_menu_keyboard(),
        )

    return ConversationHandler.END


async def admin_delete_password(update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> int:
    password = update.message.text.strip()

    if pw_delete(password):
        await update.message.reply_text(
            f"🗑️ পাসওয়ার্ড ডিলিট হয়েছে: `{password}`\n"
            "ওই ইউজার আর বট ব্যবহার করতে পারবে না।",
            parse_mode="Markdown",
            reply_markup=admin_menu_keyboard(),
        )
    else:
        await update.message.reply_text(
            f"❌ পাসওয়ার্ড পাওয়া যায়নি: `{password}`",
            parse_mode="Markdown",
            reply_markup=admin_menu_keyboard(),
        )

    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════════════════
#  🚀  MAIN
# ════════════════════════════════════════════════════════════════════════════

def main() -> None:
    db_init()

    app = Application.builder().token(BOT_TOKEN).build()

    # ── User conversation (signal flow) ─────────────────────────────────────
    user_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(button_router, pattern="^(signal|help|cancel)$")],
        states={
            WAIT_PASSWORD: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_password),
            ],
            WAIT_SCREENSHOT: [
                MessageHandler(filters.PHOTO, receive_screenshot),
                MessageHandler(filters.ALL & ~filters.COMMAND, non_photo_in_screenshot),
            ],
        },
        fallbacks=[CallbackQueryHandler(button_router, pattern="^cancel$")],
        per_message=False,
    )

    # ── Admin conversation ───────────────────────────────────────────────────
    admin_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(admin_button_router, pattern="^adm_")],
        states={
            ADMIN_ADD_PASSWORD:    [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_add_password)],
            ADMIN_DELETE_PASSWORD: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_delete_password)],
        },
        fallbacks=[],
        per_message=False,
    )

    # ── Register handlers ────────────────────────────────────────────────────
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("admin", cmd_admin))
    app.add_handler(user_conv)
    app.add_handler(admin_conv)

    logger.info("🤖 COTEX AI SIGNAL BOT চালু হচ্ছে...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
