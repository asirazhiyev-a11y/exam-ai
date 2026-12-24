"""EXAM.AI V16: run next to .env, never prints secret values."""
import json
import secrets
import sys
import urllib.request
import urllib.error
from pathlib import Path
from dotenv import dotenv_values, set_key

ENV = Path(__file__).resolve().parent / ".env"

def post(url, data, headers=None):
    try:
        req = urllib.request.Request(url, data=json.dumps(data).encode(),
            headers={"Content-Type": "application/json", **(headers or {})})
        with urllib.request.urlopen(req, timeout=35) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code}") from None
    except Exception:
        raise RuntimeError("Ошибка соединения или ответа сервера") from None

def main():
    action = sys.argv[1] if len(sys.argv) == 2 else ""
    if not ENV.exists():
        raise RuntimeError("Помести setup_webhook.py рядом с существующим .env")
    cfg = dotenv_values(ENV)
    if action == "prepare":
        for name in ("TELEGRAM_WEBHOOK_SECRET", "EXAM_TG_CRON_SECRET"):
            if not cfg.get(name):
                set_key(str(ENV), name, secrets.token_hex(32))
        print("Готово. Два секрета находятся в .env. Не отправляй их в GitHub.")
        return
    if action not in ("enable", "status", "disable"):
        print("Команды: prepare | enable | status | disable")
        return
    token = cfg.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("Отсутствует TELEGRAM_BOT_TOKEN в .env")
    def tg(method, body):
        data = post("https://api.telegram.org/bot" + token + "/" + method, body)
        if not data.get("ok"):
            raise RuntimeError("Telegram отклонил запрос")
        return data.get("result")
    if action == "enable":
        url = (cfg.get("SUPABASE_URL") or "").rstrip("/") + "/functions/v1/telegram-bot"
        if not url.startswith("https://") or not cfg.get("TELEGRAM_WEBHOOK_SECRET") or not cfg.get("EXAM_TG_CRON_SECRET"):
            raise RuntimeError("Проверь SUPABASE_URL и выполни prepare")
        health = post(url, {"action":"health"}, {"x-exam-cron-secret":cfg["EXAM_TG_CRON_SECRET"]})
        if not health.get("ok"):
            raise RuntimeError("Облачная функция не прошла проверку")
        if not tg("setWebhook", {"url":url,"secret_token":cfg["TELEGRAM_WEBHOOK_SECRET"],
            "max_connections":1,"allowed_updates":["message","callback_query"],"drop_pending_updates":False}):
            raise RuntimeError("Telegram не подключил webhook")
        print("Webhook подключён. Открой Telegram и отправь /start.")
    elif action == "disable":
        if not tg("deleteWebhook", {"drop_pending_updates":False}):
            raise RuntimeError("Webhook не отключён")
        print("Webhook отключён. Теперь можно запустить локальный exam_bot.py.")
    else:
        info = tg("getWebhookInfo", {})
        print("Webhook:", "подключён" if info.get("url") else "отключён")
        print("Ожидающих обновлений:", info.get("pending_update_count", 0))
        print("Последняя ошибка от Telegram:", "есть (проверь логи Edge Function)" if info.get("last_error_date") else "нет")

if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        print(exc)
        sys.exit(1)
