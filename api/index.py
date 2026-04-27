import os
from io import BytesIO

import edge_tts
import httpx
from fastapi import FastAPI, Header, HTTPException, Request

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET", "")
TG_API = f"https://api.telegram.org/bot{BOT_TOKEN}"

MAX_CHARS = 1000

VOICES = {
    ("uz", "f"): "uz-UZ-MadinaNeural",
    ("uz", "m"): "uz-UZ-SardorNeural",
    ("en", "f"): "en-US-AriaNeural",
    ("en", "m"): "en-US-GuyNeural",
    ("ru", "f"): "ru-RU-SvetlanaNeural",
    ("ru", "m"): "ru-RU-DmitryNeural",
}

LANG_KEYBOARD = {
    "inline_keyboard": [
        [
            {"text": "Uzbek", "callback_data": "lang:uz"},
            {"text": "English", "callback_data": "lang:en"},
            {"text": "Russian", "callback_data": "lang:ru"},
        ]
    ]
}


def gender_keyboard(lang: str) -> dict:
    return {
        "inline_keyboard": [
            [
                {"text": "Female", "callback_data": f"gen:{lang}:f"},
                {"text": "Male", "callback_data": f"gen:{lang}:m"},
            ]
        ]
    }


app = FastAPI()


async def tg(method: str, **payload):
    async with httpx.AsyncClient(timeout=15) as c:
        r = await c.post(f"{TG_API}/{method}", json=payload)
        return r.json()


async def tg_send_audio(chat_id: int, audio_bytes: bytes, performer: str):
    async with httpx.AsyncClient(timeout=20) as c:
        files = {"audio": ("speech.mp3", audio_bytes, "audio/mpeg")}
        data = {
            "chat_id": str(chat_id),
            "title": "Text to Speech",
            "performer": performer,
        }
        r = await c.post(f"{TG_API}/sendAudio", data=data, files=files)
        return r.json()


async def synth(text: str, voice: str) -> bytes:
    audio = BytesIO()
    communicate = edge_tts.Communicate(text, voice)
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio.write(chunk["data"])
    return audio.getvalue()


async def handle_message(msg: dict):
    text = (msg.get("text") or "").strip()
    chat = msg.get("chat") or {}
    chat_id = chat.get("id")
    msg_id = msg.get("message_id")
    if chat_id is None or not text:
        return

    if text.startswith("/start"):
        await tg(
            "sendMessage",
            chat_id=chat_id,
            text="Send any text and I will convert it to speech.\nLanguages: Uzbek, English, Russian.",
        )
        return

    if len(text) > MAX_CHARS:
        await tg(
            "sendMessage",
            chat_id=chat_id,
            text=f"Text too long ({len(text)} chars). Max {MAX_CHARS}.",
        )
        return

    await tg(
        "sendMessage",
        chat_id=chat_id,
        text="Choose language:",
        reply_to_message_id=msg_id,
        reply_markup=LANG_KEYBOARD,
    )


async def handle_callback(cb: dict):
    cb_id = cb.get("id")
    data = cb.get("data", "")
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    msg_id = msg.get("message_id")

    await tg("answerCallbackQuery", callback_query_id=cb_id)

    if chat_id is None or msg_id is None:
        return

    if data.startswith("lang:"):
        lang = data.split(":", 1)[1]
        if lang not in {"uz", "en", "ru"}:
            return
        await tg(
            "editMessageText",
            chat_id=chat_id,
            message_id=msg_id,
            text="Choose voice:",
            reply_markup=gender_keyboard(lang),
        )
        return

    if data.startswith("gen:"):
        parts = data.split(":")
        if len(parts) != 3:
            return
        _, lang, gender = parts
        voice = VOICES.get((lang, gender))
        if not voice:
            return

        original = msg.get("reply_to_message") or {}
        text = (original.get("text") or "").strip()
        if not text:
            await tg(
                "editMessageText",
                chat_id=chat_id,
                message_id=msg_id,
                text="Original text not found. Send it again, please.",
            )
            return

        await tg(
            "editMessageText",
            chat_id=chat_id,
            message_id=msg_id,
            text=f"Generating ({lang}, {gender})...",
        )

        try:
            audio_bytes = await synth(text, voice)
            if not audio_bytes:
                await tg(
                    "editMessageText",
                    chat_id=chat_id,
                    message_id=msg_id,
                    text="No audio produced. Try different text.",
                )
                return
            await tg_send_audio(chat_id, audio_bytes, performer=voice)
            await tg("deleteMessage", chat_id=chat_id, message_id=msg_id)
        except Exception as e:
            await tg(
                "editMessageText",
                chat_id=chat_id,
                message_id=msg_id,
                text=f"Error: {e}",
            )


@app.post("/api/webhook")
async def webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
):
    if WEBHOOK_SECRET and x_telegram_bot_api_secret_token != WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="bad secret")

    update = await request.json()
    if "message" in update:
        await handle_message(update["message"])
    elif "callback_query" in update:
        await handle_callback(update["callback_query"])
    return {"ok": True}


@app.get("/")
async def root():
    return {"status": "TextVoiceBot is running"}


@app.get("/api/webhook")
async def webhook_health():
    return {"status": "ok"}
