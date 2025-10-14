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
BOT_USERNAME = ""                         # <-- bot username (no @)
FORCE_JOIN = ""                   # <-- set your channel (e.g. @MyChannel OR -1001234567890)

import os
import time
import threading
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes

# -----------------------------
# BOT CONFIG
# -----------------------------
BOT_TOKEN = "8381238792:AAGuksKZyZClO6CrS3TFDgvgmGgtc6boMls"
OWNER_USERNAME = "filetolink_share_bot"  # replace with your telegram username (without @)
FORCE_JOIN_CHANNEL = "@COURSE_LIST_DARKODARK1"  # replace with your channel username

# -----------------------------
# FILE HANDLING
# -----------------------------
UPLOAD_DIR = "uploaded_files"
os.makedirs(UPLOAD_DIR, exist_ok=True)

user_files = {}  # store user uploaded file paths


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Start command"""
    await update.message.reply_text(
        "👋 Welcome! Send me any file and I’ll generate a temporary download link (valid for 10 minutes)."
    )


async def check_join(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Check if user joined channel"""
    user_id = update.effective_user.id
    try:
        member = await context.bot.get_chat_member(FORCE_JOIN_CHANNEL, user_id)
        return member.status in ["member", "administrator", "creator"]
    except Exception as e:
        print("Join check failed:", e)
        return False


async def handle_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle file upload"""
    user = update.effective_user
    joined = await check_join(update, context)

    if not joined:
        await update.message.reply_text(
            f"🚫 You must join {FORCE_JOIN_CHANNEL} to use this bot.\n\nJoin and then type /start again."
        )
        return

    file = update.message.document or update.message.video or update.message.audio or update.message.photo[-1]

    if not file:
        await update.message.reply_text("❌ Unsupported file type. Please send a document, photo, video, or audio.")
        return

    file_name = file.file_name if hasattr(file, "file_name") else f"{int(time.time())}.jpg"
    file_path = os.path.join(UPLOAD_DIR, file_name)

    new_file = await file.get_file()
    await new_file.download_to_drive(file_path)

    user_files[user.id] = file_path
    link = f"https://t.me/{OWNER_USERNAME}?start=file_{user.id}"

    await update.message.reply_text(
        f"✅ File uploaded successfully!\n\n🔗 Your temporary link:\n{link}\n\n⏳ This file will be auto-deleted after 10 minutes."
    )

    # Schedule file deletion
    threading.Thread(target=delete_file_after_delay, args=(file_path, 600), daemon=True).start()


def delete_file_after_delay(file_path, delay):
    """Deletes file after delay"""
    time.sleep(delay)
    if os.path.exists(file_path):
        os.remove(file_path)
        print(f"🗑️ File deleted: {file_path}")


async def get_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handles link start argument"""
    args = context.args
    if not args:
        await update.message.reply_text("Send me a file to get started!")
        return

    if args[0].startswith("file_"):
        user_id = int(args[0].split("_")[1])
        file_path = user_files.get(user_id)

        if not file_path or not os.path.exists(file_path):
            await update.message.reply_text("⚠️ This file has expired or been deleted.")
            return

        await update.message.reply_document(document=open(file_path, "rb"))
        await update.message.reply_text("✅ File delivered successfully!")


# -----------------------------
# MAIN APP
# -----------------------------
app = ApplicationBuilder().token(BOT_TOKEN).build()
app.add_handler(CommandHandler("start", start))
app.add_handler(MessageHandler(filters.Document.ALL | filters.Video.ALL | filters.Audio.ALL | filters.PHOTO, handle_file))
app.add_handler(CommandHandler("get", get_file))

print("🤖 Bot is running...")
app.run_polling()
