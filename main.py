from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes
import os
import uuid

TOKEN = os.getenv("TOKEN")  # read from secrets

file_storage = {}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    if args:
        key = args[0]
        if key in file_storage:
            for file_id in file_storage[key]:
                await update.message.reply_document(file_id)
            await update.message.reply_text("📦 All files sent!")
        else:
            await update.message.reply_text("❌ Invalid or expired link.")
    else:
        await update.message.reply_text("👋 Send me files, then type /getlink to get a share link!")

async def handle_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    if user_id not in file_storage:
        file_storage[user_id] = []
    file_storage[user_id].append(update.message.document.file_id)
    await update.message.reply_text("✅ File saved! Send /getlink when you are done uploading.")

async def get_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    if user_id not in file_storage or not file_storage[user_id]:
        await update.message.reply_text("❌ You haven’t uploaded any files.")
        return
    unique_id = str(uuid.uuid4())
    file_storage[unique_id] = file_storage[user_id]
    del file_storage[user_id]
    await update.message.reply_text(
        f"🔗 Here’s your link:\nhttps://t.me/{context.bot.username}?start={unique_id}"
    )

app = ApplicationBuilder().token(TOKEN).build()
app.add_handler(CommandHandler("start", start))
app.add_handler(MessageHandler(filters.Document.ALL, handle_file))
app.add_handler(CommandHandler("getlink", get_link))

print("✅ Bot started... Waiting for messages.")
app.run_polling()
