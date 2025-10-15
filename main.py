# main.py
import os
import sqlite3
import uuid
import time
import threading
import requests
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
BOT_USERNAME = "filetolink_share_bot"
FORCE_JOIN_CHANNEL = "@COURSE_LIST_DARKODARK1"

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
    c.execute('''
      CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        api_key TEXT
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

def save_user_api(user_id, api_key):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO users (user_id, api_key) VALUES (?, ?)", (user_id, api_key))
    conn.commit()
    conn.close()

def get_user_api(user_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT api_key FROM users WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else None

# ===== SHORTENER =====
def shorten_link(api_key, original_url):
    try:
        api_url = f"https://api.cutt.ly/v2/shorten?key={api_key}&short={original_url}"
        r = requests.get(api_url)
        data = r.json()
        if data['url']['status'] == 7:
            return data['url']['shortLink']
        else:
            return None
    except Exception as e:
        print("Shorten error:", e)
        return None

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

# ===== COMMANDS =====
async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    allowed = await check_channel_membership(update, context)
    if not allowed:
        return

    if not args:
        await update.message.reply_text(
            "👋 Send me any files (video, audio, document, photo, etc.).\n"
            "When finished, send /done to generate a permanent download link.\n\n"
            "💡 You can also add your own shortener API using:\n/setshortener YOUR_API_KEY"
        )
        return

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

    # 🔗 Try to shorten using user's API
    api_key = get_user_api(uid)
    if api_key:
        short_link = shorten_link(api_key, link)
        if short_link:
            link = short_link

    await update.message.reply_text(f"🎉 Files grouped! This link is permanent:\n\n{link}")

async def setshortener_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if len(context.args) < 1:
        await update.message.reply_text("⚙️ Usage: `/setshortener YOUR_API_KEY`", parse_mode="Markdown")
        return

    api_key = context.args[0]
    save_user_api(update.message.from_user.id, api_key)
    await update.message.reply_text("✅ Your shortener API key has been saved!")

async def shortenerstatus_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    api_key = get_user_api(update.message.from_user.id)
    if api_key:
        await update.message.reply_text(f"🔑 Your shortener API key is set.\n\n(API: {api_key[:4]}******)")
    else:
        await update.message.reply_text("⚠️ You haven't set a shortener API yet.\nUse /setshortener YOUR_API_KEY")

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
    app.add_handler(CommandHandler("setshortener", setshortener_handler))
    app.add_handler(CommandHandler("shortenerstatus", shortenerstatus_handler))
    app.add_handler(MessageHandler(filters.ALL & (~filters.COMMAND), file_handler))
    print("✅ Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()
    run_bot()
