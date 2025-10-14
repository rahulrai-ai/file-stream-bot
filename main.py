# main.py
import os
import sqlite3
import uuid
import logging
from telegram import Update, __version__ as tg_ver
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# -------- CONFIG --------
BOT_TOKEN = "8381238792:AAGuksKZyZClO6CrS3TFDgvgmGgtc6boMls"   # <-- put your token here
BOT_USERNAME = "filetolink_share_bot"                         # <-- bot username (no @)
FORCE_JOIN = "@your_channel_username_or_id"                   # <-- set your channel (e.g. @MyChannel OR -1001234567890)

# If you'd rather use environment variables:
# BOT_TOKEN = os.getenv("BOT_TOKEN")
# FORCE_JOIN = os.getenv("FORCE_JOIN")
# BOT_USERNAME = os.getenv("BOT_USERNAME")

# -------- LOGGING --------
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# -------- DATABASE --------
DB = "files.db"

def init_db():
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("""
      CREATE TABLE IF NOT EXISTS groups (
        token TEXT PRIMARY KEY,
        uploader_id INTEGER,
        created_at INTEGER
      )
    """)
    c.execute("""
      CREATE TABLE IF NOT EXISTS files (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        group_token TEXT,
        file_id TEXT,
        filename TEXT,
        mime TEXT
      )
    """)
    conn.commit()
    conn.close()

init_db()

# -------- In-memory pending uploads (per user) --------
pending_uploads = {}  # user_id -> list of (file_id, filename, mime)

# -------- Helpers --------
def save_group_and_files(token, uploader_id, files):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("INSERT INTO groups (token, uploader_id, created_at) VALUES (?, ?, strftime('%s','now'))",
              (token, uploader_id))
    for file_id, filename, mime in files:
        c.execute("INSERT INTO files (group_token, file_id, filename, mime) VALUES (?, ?, ?, ?)",
                  (token, file_id, filename, mime))
    conn.commit()
    conn.close()

def get_files_for_token(token):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT file_id, filename FROM files WHERE group_token = ?", (token,))
    rows = c.fetchall()
    conn.close()
    return rows

def get_groups_by_uploader(uploader_id):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT token FROM groups WHERE uploader_id = ?", (uploader_id,))
    rows = [r[0] for r in c.fetchall()]
    conn.close()
    return rows

def delete_group(token):
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("DELETE FROM files WHERE group_token = ?", (token,))
    c.execute("DELETE FROM groups WHERE token = ?", (token,))
    conn.commit()
    conn.close()

# -------- Force-join check --------
async def user_in_channel(context: ContextTypes.DEFAULT_TYPE, user_id: int) -> bool:
    """Return True if user is member of FORCE_JOIN channel."""
    try:
        member = await context.bot.get_chat_member(FORCE_JOIN, user_id)
        # statuses: "creator","administrator","member","restricted","left","kicked"
        return member.status in ("creator", "administrator", "member")
    except Exception as e:
        # bot might not be admin in channel or channel invalid
        logger.debug("Channel membership check failed: %s", e)
        return False

async def require_join(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    user_id = update.effective_user.id
    joined = await user_in_channel(context, user_id)
    if not joined:
        await update.effective_message.reply_text(
            f"🚫 You must join {FORCE_JOIN} to use this bot.\n"
            f"Please join the channel and try again."
        )
        return False
    return True

# -------- Handlers --------
async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # If opened with start <token>, args will exist
    args = context.args
    if not args:
        text = (
            "👋 Welcome!\n\n"
            "Send me files (documents, videos, audio, photos). When finished send /done\n"
            "I'll return one permanent link that you can share.\n\n"
            "Commands:\n"
            "/done - create link from uploaded files\n"
            "/mygroups - list your created links\n"
            "/delete <token> - delete a group (uploader or owner)\n"
        )
        await update.message.reply_text(text)
        return

    # If user opened bot via deep link /start <token>
    token = args[0]
    # Check membership
    if not await require_join(update, context):
        return

    rows = get_files_for_token(token)
    if not rows:
        await update.message.reply_text("❌ No files available for this link.")
        return

    await update.message.reply_text(f"📦 Sending {len(rows)} files...")
    for file_id, filename in rows:
        try:
            await update.message.reply_document(chat_id=update.effective_chat.id, document=file_id, filename=filename)
        except Exception as e:
            logger.exception("Error sending file")
            await update.message.reply_text(f"Error sending {filename}: {e}")

async def file_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # require join
    if not await require_join(update, context):
        return

    msg = update.message
    uid = msg.from_user.id

    # pick file object
    file_obj = None
    filename = None
    mime = None

    if msg.document:
        file_obj = msg.document
        filename = file_obj.file_name
        mime = file_obj.mime_type
    elif msg.video:
        file_obj = msg.video
        filename = getattr(file_obj, "file_name", "video.mp4")
        mime = "video/*"
    elif msg.audio:
        file_obj = msg.audio
        filename = getattr(file_obj, "file_name", "audio.mp3")
        mime = "audio/*"
    elif msg.photo:
        file_obj = msg.photo[-1]
        filename = "photo.jpg"
        mime = "image/jpeg"
    elif msg.voice:
        file_obj = msg.voice
        filename = "voice.ogg"
        mime = "audio/ogg"
    else:
        await msg.reply_text("❌ Unsupported file type. Send document, video, audio, photo, or voice.")
        return

    file_id = file_obj.file_id
    pending_uploads.setdefault(uid, []).append((file_id, filename, mime))
    await msg.reply_text(f"✅ Saved: {filename} — send more or /done to create link.")

async def done_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # require join
    if not await require_join(update, context):
        return

    uid = update.effective_user.id
    files = pending_uploads.get(uid)
    if not files:
        await update.message.reply_text("You have no pending files. Send files first.")
        return

    token = uuid.uuid4().hex
    save_group_and_files(token, uid, files)
    # remove pending
    del pending_uploads[uid]

    link = f"https://t.me/{BOT_USERNAME}?start={token}"
    await update.message.reply_text(f"🎉 Group created! Permanent link:\n{link}")

async def mygroups_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    groups = get_groups_by_uploader(uid)
    if not groups:
        await update.message.reply_text("You have not created any groups yet.")
        return
    text = "Your groups:\n" + "\n".join(groups)
    await update.message.reply_text(text)

async def delete_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    if not args:
        await update.message.reply_text("Usage: /delete <token>")
        return
    token = args[0]
    uid = update.effective_user.id

    # only allow uploader (or bot owner) to delete
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("SELECT uploader_id FROM groups WHERE token = ?", (token,))
    row = c.fetchone()
    conn.close()
    if not row:
        await update.message.reply_text("Token not found.")
        return
    uploader_id = row[0]
    BOT_OWNER_ID = None  # set to your Telegram user id if you want to allow global delete
    if uid != uploader_id and uid != BOT_OWNER_ID:
        await update.message.reply_text("You are not allowed to delete this group.")
        return

    delete_group(token)
    await update.message.reply_text("✅ Group deleted (files and group removed).")

# -------- Main --------
def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_handler))
    app.add_handler(CommandHandler("done", done_handler))
    app.add_handler(CommandHandler("mygroups", mygroups_handler))
    app.add_handler(CommandHandler("delete", delete_handler))
    # catch file messages (documents, video, audio, photo, voice)
    app.add_handler(MessageHandler(filters.ALL & (~filters.COMMAND), file_handler))

    logger.info("Bot started")
    app.run_polling()

if __name__ == "__main__":
    main()
