from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters
import os

# === Your Bot Token from BotFather ===
TOKEN = "8381238792:AAGuksKZyZClO6CrS3TFDgvgmGgtc6boMls"

# === Folder to save uploaded files ===
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)


# === Start Command ===
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("👋 Hello! Send me a file and I’ll generate a download link for you.")


# === Handle File Uploads ===
async def handle_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    file = await update.message.document.get_file()
    file_name = update.message.document.file_name
    file_path = os.path.join(UPLOAD_DIR, file_name)

    # Download the file locally
    await file.download_to_drive(file_path)

    # Generate a pseudo link (for demo purpose)
    link = f"https://your-app-name.railway.app/{file_name}"
    await update.message.reply_text(f"✅ File saved!\n\n📎 File Name: {file_name}\n🔗 Link: {link}")


# === Main Function ===
def main():
    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_file))

    print("✅ Bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
