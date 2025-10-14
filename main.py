import os
import json
from uuid import uuid4
from pyrogram import Client, filters
from pyrogram.types import Message
from flask import Flask, jsonify, request

# ------------------------------
# 🔹 CONFIGURATION SECTION
# ------------------------------
BOT_TOKEN = "8381238792:AAGuksKZyZClO6CrS3TFDgvgmGgtc6boMls"
API_ID = 24323232   # replace with your actual Telegram API ID
API_HASH = "your_api_hash_here"  # replace with your actual API hash
OWNER_ID = 123456789  # your Telegram user ID
FORCE_JOIN = "@YourChannelUsername"  # channel user must join (e.g., "@TechUpdatesX")

# ------------------------------
# 🔹 TELEGRAM BOT SETUP
# ------------------------------
bot = Client("file_stream_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

# Load existing files DB if available
if os.path.exists("files_db.json"):
    with open("files_db.json", "r") as f:
        files_db = json.load(f)
else:
    files_db = {}

# ------------------------------
# 🔹 FLASK APP (for external link)
# ------------------------------
app = Flask(__name__)

@app.route("/")
def home():
    return "Telegram File Stream Bot is Running Successfully ✅"

@app.route("/get/<token>")
def get_file(token):
    if token not in files_db:
        return jsonify({"error": "File not found or removed."}), 404
    file_data = files_db[token]
    return jsonify({
        "file_name": file_data["file_name"],
        "telegram_file_id": file_data["file_id"],
        "message": "Use this file ID to download via bot."
    })

# ------------------------------
# 🔹 CHECK IF USER JOINED CHANNEL
# ------------------------------
async def is_user_joined(client, user_id):
    try:
        member = await client.get_chat_member(FORCE_JOIN, user_id)
        return member.status in ["member", "administrator", "creator"]
    except Exception:
        return False

# ------------------------------
# 🔹 BOT COMMAND HANDLERS
# ------------------------------
@bot.on_message(filters.command("start"))
async def start(_, message: Message):
    user = message.from_user
    text = (
        f"👋 Hello {user.first_name}!\n\n"
        "📤 Send me any file or video and I will generate a **permanent download link** for you.\n"
        "🔗 You can share this link with anyone, and they can access the file anytime!"
    )
    await message.reply_text(text)

@bot.on_message(filters.document | filters.video | filters.audio | filters.photo)
async def handle_file(_, message: Message):
    user_id = message.from_user.id

    # Force Join Check
    if FORCE_JOIN:
        joined = await is_user_joined(bot, user_id)
        if not joined:
            await message.reply_text(
                f"🚫 To use this bot, please join our channel first:\n👉 {FORCE_JOIN}"
            )
            return

    file = message.document or message.video or message.audio or message.photo
    file_id = file.file_id
    file_name = getattr(file, "file_name", "unnamed_file")

    # Generate unique token for this file
    token = str(uuid4())

    # Save file info in files_db
    files_db[token] = {"file_id": file_id, "file_name": file_name}
    with open("files_db.json", "w") as f:
        json.dump(files_db, f)

    # Generate link
    link = f"https://your-railway-app-url.up.railway.app/get/{token}"

    await message.reply_text(
        f"✅ **File saved successfully!**\n\n"
        f"📁 **Name:** `{file_name}`\n"
        f"🔗 **Permanent Link:** [Click Here]({link})\n\n"
        f"Share this link with anyone. It will never expire 🚀",
        disable_web_page_preview=True
    )

# ------------------------------
# 🔹 RUN BOTH BOT + WEB SERVER
# ------------------------------
import threading

def run_flask():
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))

if __name__ == "__main__":
    threading.Thread(target=run_flask).start()
    bot.run()
# main.py
import os
import sqlite3
import uuid
import time
import threading
from flask import Flask, jsonify
from telegram import Update, ChatMember
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

# ===== CONFIG =====
BOT_TOKEN = "8381238792:AAGuksKZyZClO6CrS3TFDgvgmGgtc6boMls"
BOT_USERNAME = "filetolink_share_bot"  # your bot username (without @)
FORCE_JOIN_CHANNEL = "@COURSE_LIST_DARKODARK1"  # replace with your channel

# ===== DB SETUP =====
DB_PATH = "files.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
      CREATE TABLE IF NOT EXISTS groups (
        token TEXT PRIMARY KEY,
        uploader_id INTEGER,
        created_at INTEGER
      )
    ''')
    c.execute('''
      CREATE TABLE IF NOT EXISTS files (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        group_token TEXT,
        file_id TEXT,
        filename TEXT,
        mime TEXT
      )
    ''')
    conn.commit()
    conn.close()

init_db()

# ===== MEMORY STORE =====
pending_uploads = {}

# ===== DATABASE FUNCTIONS =====
def save_group_and_files(token, uploader_id, files):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO groups (token, uploader_id, created_at) VALUES (?, ?, ?)",
              (token, uploader_id, int(time.time())))
    for file_id, filename, mime in files:
        c.execute("INSERT INTO files (group_token, file_id, filename, mime) VALUES (?, ?, ?, ?)",
                  (token, file_id, filename, mime))
    conn.commit()
    conn.close()

def get_files_for_token(token):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT file_id, filename FROM files WHERE group_token = ?", (token,))
    rows = c.fetchall()
    conn.close()
    return rows

def delete_files(token):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM files WHERE group_token = ?", (token,))
    conn.commit()
    conn.close()

# ===== TELEGRAM HELPERS =====
async def check_channel_membership(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        member = await context.bot.get_chat_member(FORCE_JOIN_CHANNEL, update.message.from_user.id)
        if member.status in [ChatMember.MEMBER, ChatMember.OWNER, ChatMember.ADMINISTRATOR]:
            return True
        else:
            await update.message.reply_text(
                f"❌ You must join {FORCE_JOIN_CHANNEL} to use this bot."
            )
            return False
    except:
        await update.message.reply_text(
            f"❌ You must join {FORCE_JOIN_CHANNEL} to use this bot."
        )
        return False

# ===== TELEGRAM HANDLERS =====
async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args

    # Force join channel
    allowed = await check_channel_membership(update, context)
    if not allowed:
        return

    if not args:
        await update.message.reply_text(
            "👋 Send me any files (video, audio, document, photo, etc.).\n"
            "When finished, send /done to generate a permanent download link."
        )
        return

    # If user opened link with token
    token = args[0]
    rows = get_files_for_token(token)
    if not rows:
        await update.message.reply_text(
            "❌ Files have already been downloaded or are no longer available."
        )
        return

    await update.message.reply_text(f"📦 Sending {len(rows)} files...")

    for file_id, filename in rows:
        try:
            await update.message.reply_document(document=file_id, filename=filename)
        except Exception as e:
            await update.message.reply_text(f"Error sending {filename}: {e}")

    # Delete files after first download
    delete_files(token)

async def file_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    allowed = await check_channel_membership(update, context)
    if not allowed:
        return

    msg = update.message
    uid = msg.from_user.id

    file_obj, filename, mime = None, None, None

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
        await msg.reply_text("❌ Unsupported file type.")
        return

    file_id = file_obj.file_id
    pending_uploads.setdefault(uid, []).append((file_id, filename, mime))
    await msg.reply_text(f"✅ File saved: {filename}\nSend more files or type /done.")

async def done_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    allowed = await check_channel_membership(update, context)
    if not allowed:
        return

    uid = update.message.from_user.id
    files = pending_uploads.get(uid)
    if not files:
        await update.message.reply_text("You haven’t sent any files yet.")
        return

    token = uuid.uuid4().hex
    save_group_and_files(token, uid, files)
    del pending_uploads[uid]

    link = f"https://t.me/{BOT_USERNAME}?start={token}"
    await update.message.reply_text(
        f"🎉 Files grouped! This link is permanent:\n\n{link}"
    )

# ===== FLASK KEEP-ALIVE =====
flask_app = Flask(__name__)

@flask_app.route("/")
def home():
    return jsonify({"status": "running"})

def run_flask():
    port = int(os.environ.get("PORT", 8080))
    flask_app.run(host="0.0.0.0", port=port)

# ===== BOT RUN =====
def run_bot():
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_handler))
    app.add_handler(CommandHandler("done", done_handler))
    app.add_handler(MessageHandler(filters.ALL & (~filters.COMMAND), file_handler))
    print("✅ Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()
    run_bot()

