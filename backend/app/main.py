"""The web server: Telegram's webhook, a health check, and (step 4) the dashboard's API."""

import asyncio
import hashlib
import hmac
import logging
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from sqlalchemy import text

from app import api, morning
from app.bot import Bot
from app.config import get_settings
from app.db import get_engine
from app.telegram import Telegram

log = logging.getLogger("tracker")


def webhook_token() -> str | None:
    """Telegram allows only A-Z a-z 0-9 _ - in a webhook secret; Render's generated value may
    contain + / =, so a hex digest of it is what Telegram gets and sends back."""
    secret = get_settings().telegram_webhook_secret
    return hashlib.sha256(secret.get_secret_value().encode()).hexdigest() if secret else None


def _bot() -> Bot:
    s = get_settings()
    if s.telegram_bot_token is None:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set")
    return Bot(Telegram(s.telegram_bot_token.get_secret_value()))


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    has_bot = bool(s.telegram_bot_token and s.telegram_bot_token.get_secret_value())
    if has_bot and s.public_base_url and s.telegram_webhook_secret:
        try:
            _bot().tg.call(
                "setWebhook",
                url=f"{s.public_base_url.rstrip('/')}/telegram/webhook",
                secret_token=webhook_token(),
                allowed_updates=["message", "callback_query"],
            )
            log.warning("Telegram webhook set")
        except Exception:
            log.exception("could not set the Telegram webhook")
    task = asyncio.create_task(_clock()) if has_bot else None
    yield
    if task:
        task.cancel()


async def _clock() -> None:
    """Checks once a minute whether the morning message is due (the server never sleeps)."""
    while True:
        try:
            await asyncio.to_thread(morning.run, _bot().tg)
        except Exception:
            log.exception("morning check failed")
        await asyncio.sleep(60)


app = FastAPI(
    title="Shalini's Tracker", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
)
app.include_router(api.router)


@app.get("/health")
def health() -> dict:
    with get_engine().connect() as c:
        c.execute(text("select 1"))
    return {"ok": True}


@app.post("/telegram/webhook")
async def webhook(
    request: Request,
    background: BackgroundTasks,
    x_telegram_bot_api_secret_token: str = Header(default=""),
) -> dict:
    token = webhook_token()
    if token is None or not hmac.compare_digest(x_telegram_bot_api_secret_token, token):
        raise HTTPException(status_code=403)
    update = await request.json()
    background.add_task(_handle, update)  # answer Telegram at once; work after
    return {"ok": True}


def _handle(update: dict) -> None:
    try:
        _bot().handle(update)
    except Exception:
        log.exception("update failed")
