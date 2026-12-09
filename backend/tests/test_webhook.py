import re

from fastapi.testclient import TestClient

from app import main


def test_webhook_token_is_telegram_safe_and_checked(monkeypatch):
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "a+b/c=")
    main.get_settings.cache_clear()
    handled = []
    monkeypatch.setattr(main, "_handle", handled.append)
    try:
        token = main.webhook_token()
        assert re.fullmatch(r"[A-Za-z0-9_-]{1,256}", token)
        c = TestClient(main.app)
        assert (
            c.post(
                "/telegram/webhook", json={}, headers={"X-Telegram-Bot-Api-Secret-Token": "a+b/c="}
            ).status_code
            == 403
        )
        ok = c.post(
            "/telegram/webhook",
            json={"update_id": 1},
            headers={"X-Telegram-Bot-Api-Secret-Token": token},
        )
        assert ok.status_code == 200 and handled == [{"update_id": 1}]
    finally:
        main.get_settings.cache_clear()
