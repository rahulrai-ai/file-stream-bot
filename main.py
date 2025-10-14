# main.py
import os
import sqlite3
import uuid
import time
import threading
from flask import Flask, jsonify
from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

# ===== CONFIG =====
BOT_TOKEN = "8381238792:AAGuksKZyZClO6CrS3TFDgvgmGgtc6boMls"  # your real bot token
BOT_USERNAME = "Fileshare_1_Bot"  # replace this with your bot's username (without @)
GROUP_EXPIRY_SECONDS = 10 * 60  # 10 minutes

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

def delete_group(token):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM files WHERE group_token = ?", (token,))
    c.execute("DELETE FROM groups WHERE token = ?", (token,))
    conn.commit()
    conn.close()

def cleanup_expired_groups():
    """Auto delete expired groups after 10 min"""
    while True:
        try:
            cutoff = int(time.time()) - GROUP_EXPIRY_SECONDS
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute("SELECT token FROM groups WHERE created_at <= ?", (cutoff,))
            tokens = [row[0] for row in c.fetchall()]
            for t in tokens:
                c.execute("DELETE FROM files WHERE group_token = ?", (t,))
                c.execute("DELETE FROM groups WHERE token = ?", (t,))
            conn.commit()
            conn.close()
        except Exception as e:
            print("Cleanup error:", e)
        time.sleep(60)

threading.Thread(target=cleanup_expired_groups, daemon=True).start()

# ===== TELEGRAM HANDLERS =====
async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    if not args:
        await update.message.reply_text(
            "👋 Send me any files (video, audio, document, photo, etc.).\n"
            "When finished, send /done to generate a download link valid for 10 minutes."
        )
        return

    token = args[0]
    rows = get_files_for_token(token)
    if not rows:
        await update.message.reply_text("❌ Invalid or expired link.")
        return

    await update.message.reply_text(f"📦 Sending {len(rows)} files...")
    for file_id, filename in rows:
        try:
            await update.message.reply_document(document=file_id, filename=filename)
        except Exception as e:
            await update.message.reply_text(f"Error sending {filename}: {e}")

async def file_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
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
        f"🎉 Files grouped! This link works for 10 minutes:\n\n{link}"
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
