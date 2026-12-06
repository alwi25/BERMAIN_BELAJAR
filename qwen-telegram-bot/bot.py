#!/usr/bin/env python3
"""Telegram bot for the Qwen model via an OpenAI-compatible API.

Config is read from environment variables only. Never put an API key
in this repo - copy .env.example to .env and fill it in locally.
"""
import os
import logging
from dotenv import load_dotenv

load_dotenv()
from openai import OpenAI
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("qwen-telegram-bot")

BASE_URL = os.environ.get("BASE_URL", "https://smartrouterai.com/v1")
API_KEY = os.environ.get("SMARTROUTER_API_KEY", "")
MODEL = os.environ.get("MODEL", "qwen3.8-27b-uncensored")
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")

client = OpenAI(base_url=BASE_URL, api_key=API_KEY)
# In-memory chat history per user id. Restarting the bot clears it.
histories: dict[int, list[dict]] = {}


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Halo! Kirim pesan apa saja, nanti aku jawab pakai model Qwen.\n"
        "/reset buat mulai obrolan baru."
    )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    histories.pop(update.effective_user.id, None)
    await update.message.reply_text("Obrolan direset. Silakan kirim pesan baru.")


async def chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    text = update.message.text or ""
    history = histories.setdefault(user_id, [])
    history.append({"role": "user", "content": text})
    # Keep the last 20 messages so the context stays bounded.
    history = history[-20:]
    histories[user_id] = history
    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")
    try:
        resp = client.chat.completions.create(model=MODEL, messages=history, temperature=0.7)
        reply = resp.choices[0].message.content or "(kosong)"
    except Exception as exc:  # noqa: BLE001 - surface the API error to the user
        log.exception("API error")
        reply = f"Maaf, API error: {exc}"
        histories[user_id] = history[:-1]
        await update.message.reply_text(reply)
        return
    history.append({"role": "assistant", "content": reply})
    histories[user_id] = history[-20:]
    # Telegram caps a message at 4096 characters.
    for i in range(0, len(reply), 4000):
        await update.message.reply_text(reply[i : i + 4000])


def main():
    if not TELEGRAM_TOKEN:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN dulu di .env")
    if not API_KEY:
        raise SystemExit("Set SMARTROUTER_API_KEY dulu di .env")
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", start))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, chat))
    log.info("Bot jalan, model=%s base=%s", MODEL, BASE_URL)
    app.run_polling()


if __name__ == "__main__":
    main()
