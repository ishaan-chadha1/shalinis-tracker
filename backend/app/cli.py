"""Command line: `python -m app.cli poll` runs the bot locally (long polling, no webhook)."""

import logging
import sys

from app.bot import Bot
from app.config import get_settings
from app.telegram import Telegram


def poll() -> None:
    s = get_settings()
    bot = Bot(Telegram(s.telegram_bot_token.get_secret_value()))
    bot.tg.call("deleteWebhook")  # the live server sets it again when it restarts
    offset = None
    print("Polling… Ctrl-C to stop.")
    while True:
        for u in bot.tg.call("getUpdates", offset=offset, timeout=25):
            offset = u["update_id"] + 1
            try:
                bot.handle(u)
            except Exception:
                logging.exception("update failed")


if __name__ == "__main__":
    {"poll": poll}[sys.argv[1] if len(sys.argv) > 1 else "poll"]()
