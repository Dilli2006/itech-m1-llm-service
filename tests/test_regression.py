"""Check the original chat and document workflows without spending provider quota."""
import json
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import main
import rag
from providers import ProviderError


def test_chat_falls_back_and_caches_completed_stream():
    calls = []

    async def stream(provider, *args, **kwargs):
        calls.append(provider)
        if provider != "nvidia":
            raise ProviderError("unavailable")
        yield "two "
        yield "parts"

    with TestClient(main.app) as client, patch.object(main, "stream_model", stream):
        for status in ("MISS", "HIT"):
            response = client.post("/chat", json={"message": "test fallback"})
            assert response.text == "two parts"
            assert response.headers["x-cache"] == status
    assert calls == ["gemini", "groq", "nvidia"]


def test_rewritten_question_uses_session_cache():
    standalone = "Name the four functions of the AI RMF Core."
    history = [{"role": "user", "content": "Tell me about the AI RMF Core."}]
    headers = {"X-Chat-Session": "a" * 32}
    calls = []

    async def stream(provider, prompt, client):
        calls.append(prompt)
        if prompt.startswith("Rewrite"):
            yield standalone
        else:
            yield '{"claims":[]}'

    with TestClient(main.app) as client, patch.object(rag, "stream_model", stream), patch.dict(rag.cache, clear=True):
        first = client.post("/answer", json={"question": "Its functions?", "history": history}, headers=headers)
        second = client.post("/answer", json={"question": standalone}, headers=headers)
        assert first.status_code == second.status_code == 200
        assert first.json() == second.json()
        assert len(calls) == 2 and standalone in calls[1]
        headers["X-Chat-Session"] = "b" * 32
        assert client.post("/answer", json={"question": standalone}, headers=headers).status_code == 200
        assert len(calls) == 3


def test_submission_files():
    cases = json.loads(Path("golden.json").read_text(encoding="utf8"))
    assert Counter(row["type"] for row in cases) == dict(text=12, table=6, scan=6, unanswerable=6)
    assert len({row["id"] for row in cases}) == 30
    assert all(not line.partition("=")[2].strip() for line in Path(".env.example").read_text().splitlines())
