"""Run once after deploying to Vercel to register the webhook with Telegram.

Usage:
  1. Set BOT_TOKEN, WEBHOOK_URL, WEBHOOK_SECRET in .env
  2. Run: .\\.venv\\Scripts\\python.exe set_webhook.py
"""
import os
import sys

import httpx
from dotenv import load_dotenv

load_dotenv()

token = os.environ.get("BOT_TOKEN")
url = os.environ.get("WEBHOOK_URL")
secret = os.environ.get("WEBHOOK_SECRET")

if not token:
    print("ERROR: BOT_TOKEN missing in .env")
    sys.exit(1)

if not url:
    print("ERROR: WEBHOOK_URL missing in .env")
    print("Example: WEBHOOK_URL=https://your-project.vercel.app/api/webhook")
    sys.exit(1)

if not secret:
    print("ERROR: WEBHOOK_SECRET missing in .env")
    print("Generate one and add to BOTH .env and Vercel env vars.")
    sys.exit(1)

resp = httpx.post(
    f"https://api.telegram.org/bot{token}/setWebhook",
    json={
        "url": url,
        "secret_token": secret,
        "allowed_updates": ["message", "callback_query"],
    },
    timeout=10,
)
print("setWebhook response:", resp.json())

info = httpx.get(f"https://api.telegram.org/bot{token}/getWebhookInfo", timeout=10).json()
print("getWebhookInfo:", info)
