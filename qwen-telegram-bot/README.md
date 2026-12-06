# Qwen Telegram Bot

Bot Telegram sederhana yang menjawab chat pakai model Qwen lewat API yang kompatibel OpenAI.

## Model

- Base URL: `https://smartrouterai.com/v1`
- Model: `qwen3.8-27b-uncensored`

## Setup

1. Buat bot di [@BotFather](https://t.me/BotFather) di Telegram, simpan tokennya.
2. Salin `.env.example` jadi `.env`, isi token bot dan API key kamu.
3. Install dependensi dan jalankan:

```bash
pip install -r requirements.txt
python bot.py
```

## Perintah

- `/start` — sapa bot
- `/help` — sama kayak `/start`
- `/reset` — hapus riwayat obrolan

## Keamanan

Jangan pernah commit file `.env` dan jangan taruh API key di repo ini. Key yang dipakai rame-rame bisa mati sewaktu-waktu, jadi pakai key kamu sendiri kalau ada.
