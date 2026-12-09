"""A small Telegram Bot API client. Tests use FakeTelegram, which records what was sent."""

from typing import Any

import httpx

Buttons = list[list[tuple[str, str]]]  # rows of (label, callback data or https:// url)


def _markup(buttons: Buttons | None) -> dict | None:
    if not buttons:
        return None
    rows = [
        [{"text": t, ("url" if d.startswith("http") else "callback_data"): d} for t, d in row]
        for row in buttons
    ]
    return {"inline_keyboard": rows}


class Telegram:
    def __init__(self, token: str):
        self.base = f"https://api.telegram.org/bot{token}"
        self.files = f"https://api.telegram.org/file/bot{token}"
        self.http = httpx.Client(timeout=30)

    def call(self, method: str, **params: Any) -> Any:
        r = self.http.post(
            f"{self.base}/{method}", json={k: v for k, v in params.items() if v is not None}
        )
        body = r.json()
        if not body.get("ok"):
            raise RuntimeError(f"Telegram {method}: {body.get('description')}")
        return body["result"]

    def send(self, chat_id: int | str, text: str, buttons: Buttons | None = None) -> None:
        self.call(
            "sendMessage",
            chat_id=chat_id,
            text=text,
            parse_mode="HTML",
            reply_markup=_markup(buttons),
            link_preview_options={"is_disabled": True},
        )

    def edit(
        self, chat_id: int | str, message_id: int, text: str, buttons: Buttons | None = None
    ) -> None:
        try:
            self.call(
                "editMessageText",
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                parse_mode="HTML",
                reply_markup=_markup(buttons),
            )
        except RuntimeError as e:
            if "not modified" not in str(e):
                raise

    def answer(self, callback_id: str, text: str | None = None) -> None:
        self.call("answerCallbackQuery", callback_query_id=callback_id, text=text)

    def typing(self, chat_id: int | str) -> None:
        self.call("sendChatAction", chat_id=chat_id, action="typing")

    def download(self, file_id: str) -> bytes:
        path = self.call("getFile", file_id=file_id)["file_path"]
        return self.http.get(f"{self.files}/{path}").content


class FakeTelegram:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, Buttons | None]] = []
        self.answers: list[str | None] = []
        self.audio: dict[str, bytes] = {}

    def send(self, chat_id, text, buttons=None):
        self.sent.append((str(chat_id), text, buttons))

    def edit(self, chat_id, message_id, text, buttons=None):
        self.sent.append((str(chat_id), text, buttons))

    def answer(self, callback_id, text=None):
        self.answers.append(text)

    def typing(self, chat_id):
        pass

    def download(self, file_id):
        return self.audio.get(file_id, b"")

    @property
    def last(self) -> str:
        return self.sent[-1][1]
