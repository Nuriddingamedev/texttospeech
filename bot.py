import os
import logging
from io import BytesIO

import edge_tts
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

VOICES = {
    ("uz", "f"): "uz-UZ-MadinaNeural",
    ("uz", "m"): "uz-UZ-SardorNeural",
    ("en", "f"): "en-US-AriaNeural",
    ("en", "m"): "en-US-GuyNeural",
    ("ru", "f"): "ru-RU-SvetlanaNeural",
    ("ru", "m"): "ru-RU-DmitryNeural",
}

LANG_BUTTONS = InlineKeyboardMarkup(
    [
        [
            InlineKeyboardButton("Uzbek", callback_data="lang:uz"),
            InlineKeyboardButton("English", callback_data="lang:en"),
            InlineKeyboardButton("Russian", callback_data="lang:ru"),
        ]
    ]
)

GENDER_BUTTONS = InlineKeyboardMarkup(
    [
        [
            InlineKeyboardButton("Female", callback_data="gender:f"),
            InlineKeyboardButton("Male", callback_data="gender:m"),
        ]
    ]
)

MAX_CHARS = 4000


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Send me any text and I will convert it to speech.\n"
        "Supported languages: Uzbek, English, Russian."
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (update.message.text or "").strip()
    if not text:
        return
    if len(text) > MAX_CHARS:
        await update.message.reply_text(
            f"Text too long ({len(text)} chars). Max {MAX_CHARS}."
        )
        return

    context.user_data["pending_text"] = text
    await update.message.reply_text("Choose language:", reply_markup=LANG_BUTTONS)


async def handle_language(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    lang = query.data.split(":", 1)[1]
    if lang not in {"uz", "en", "ru"}:
        await query.edit_message_text("Unknown language.")
        return

    if "pending_text" not in context.user_data:
        await query.edit_message_text("Session expired. Send the text again, please.")
        return

    context.user_data["pending_lang"] = lang
    await query.edit_message_text("Choose voice:", reply_markup=GENDER_BUTTONS)


async def handle_gender(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    gender = query.data.split(":", 1)[1]
    lang = context.user_data.pop("pending_lang", None)
    text = context.user_data.pop("pending_text", None)

    if not lang or not text:
        await query.edit_message_text("Session expired. Send the text again, please.")
        return

    voice = VOICES.get((lang, gender))
    if voice is None:
        await query.edit_message_text("Unknown voice.")
        return

    await query.edit_message_text(f"Generating speech ({lang}, {gender})...")

    try:
        audio = BytesIO()
        communicate = edge_tts.Communicate(text, voice)
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio.write(chunk["data"])
        audio.seek(0)

        if audio.getbuffer().nbytes == 0:
            await query.edit_message_text("No audio produced. Try different text.")
            return

        await context.bot.send_audio(
            chat_id=query.message.chat_id,
            audio=audio,
            filename="speech.mp3",
            title="Text to Speech",
            performer=voice,
        )
        await query.delete_message()
    except Exception as e:
        logger.exception("TTS failed")
        await query.edit_message_text(f"Error generating speech: {e}")


def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN missing. Copy .env.example to .env and fill it in.")

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(CallbackQueryHandler(handle_language, pattern=r"^lang:"))
    app.add_handler(CallbackQueryHandler(handle_gender, pattern=r"^gender:"))

    logger.info("Bot started.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
