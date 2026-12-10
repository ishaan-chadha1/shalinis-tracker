import base64
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import create_engine, text

os.environ.update(
    DATABASE_URL="sqlite://",
    PII_KEY=base64.b64encode(b"k" * 32).decode(),
    HMAC_KEY=base64.b64encode(b"h" * 32).decode(),
    TUTOR_TELEGRAM_ID="111",
    TELEGRAM_BOT_TOKEN="test",
    SESSION_SECRET=base64.b64encode(b"s" * 32).decode(),
)

from app import models  # noqa: F401
from app.bot import Bot
from app.config import get_settings
from app.db import Base
from app.telegram import FakeTelegram

get_settings.cache_clear()


@pytest.fixture
def engine(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 't.db'}")
    Base.metadata.create_all(eng)
    # The same rule as the real database's triggers: history is added to, never changed.
    with eng.begin() as c:
        for t in ("lesson", "attendance", "mark", "payment", "next_class"):
            for op in ("UPDATE", "DELETE"):
                c.execute(
                    text(
                        f"CREATE TRIGGER {t}_no_{op.lower()} BEFORE {op} ON {t} "
                        f"BEGIN SELECT RAISE(ABORT, '{op} on {t} is not allowed'); END"
                    )
                )
    return eng


@pytest.fixture
def bot(engine):
    return Bot(FakeTelegram(), engine)


def today():
    """Today in India, as the app sees it (not the test machine's date)."""
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def say(bot, text, user=111):
    bot.handle(
        {"message": {"from": {"id": user}, "chat": {"id": user, "type": "private"}, "text": text}}
    )


def tap(bot, data, user=111):
    bot.handle(
        {
            "callback_query": {
                "id": "c",
                "from": {"id": user},
                "data": data,
                "message": {"chat": {"id": user, "type": "private"}},
            }
        }
    )
