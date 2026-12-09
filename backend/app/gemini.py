"""A thin Gemini REST client (generateContent), with retries on busy or empty answers."""

import base64
import json
import time

import httpx

API = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiError(RuntimeError):
    pass


class Gemini:
    def __init__(self, api_key: str, model: str, retries: int = 2):
        self.api_key, self.model, self.retries = api_key, model, retries
        self.http = httpx.Client(timeout=120)

    def json(self, parts: list[dict], schema: dict) -> dict:
        body = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": schema,
                "thinkingConfig": {"thinkingLevel": "low"},
            },
        }
        for attempt in range(self.retries + 1):
            last = attempt == self.retries
            try:
                r = self.http.post(
                    f"{API}/{self.model}:generateContent",
                    json=body,
                    headers={"x-goog-api-key": self.api_key},
                )
            except httpx.TransportError:
                if last:
                    raise
                time.sleep(2**attempt)
                continue
            if r.status_code in (429, 500, 502, 503, 504) and not last:
                time.sleep(2**attempt)
                continue
            if r.status_code != 200:
                raise GeminiError(f"HTTP {r.status_code}: {r.text[:300]}")
            try:
                parts = r.json()["candidates"][0]["content"]["parts"]
                return json.loads("".join(p.get("text", "") for p in parts))
            except (KeyError, IndexError, ValueError):
                if last:
                    raise GeminiError(f"no usable answer: {r.text[:300]}") from None
                time.sleep(2**attempt)
        raise AssertionError("unreachable")


def audio(data: bytes, mime: str) -> dict:
    return {"inlineData": {"mimeType": mime, "data": base64.b64encode(data).decode()}}


def text(t: str) -> dict:
    return {"text": t}
