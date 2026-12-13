import asyncio
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import limits
import main
import providers


class Controls(unittest.TestCase):
    def setUp(self):
        main.cache.clear()
        main.app.middleware_stack = None
        self.client = TestClient(main.app)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def test_session_cache_and_limits(self):
        calls = []

        async def stream(provider, prompt, client, **options):
            calls.append(provider)
            yield "answer"

        with patch.object(main, "stream_model", stream):
            payload = {"message": "hello"}
            for expected in ("MISS", "HIT"):
                reply = self.client.post("/chat", json=payload)
                self.assertEqual(reply.headers["x-cache"], expected)
                self.assertIn("no-store", reply.headers["cache-control"])
            self.client.cookies.clear()
            self.assertEqual(self.client.post("/chat", json=payload).headers["x-cache"], "MISS")
            self.assertEqual(len(calls), 2)
            for _ in range(7):
                self.assertEqual(self.client.post("/chat", json=payload).status_code, 200)
            limited = self.client.post("/extract", json={"text": "receipt"})
            self.assertEqual(limited.status_code, 429)
            self.assertIn("retry-after", limited.headers)

    def test_input_rejections(self):
        self.assertEqual(self.client.post("/chat", content="text").status_code, 415)
        response = self.client.post("/extract", json={"text": "a" * limits.MAX_BODY})
        self.assertEqual(response.status_code, 413)
        response = self.client.post("/chat", json={"message": ["private content"]})
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("private content", response.text)

    def test_global_window_expires(self):
        guard = limits.RequestLimits(None)
        for i in range(limits.MAX_PER_MINUTE):
            self.assertEqual(guard.admit(i, 0), 0)
        self.assertGreater(guard.admit(99, 1), 0)
        self.assertEqual(guard.admit(99, 61), 0)

    def test_hour_budget(self):
        guard = limits.RequestLimits(None)
        with patch.object(limits, "MAX_PER_HOUR", 2):
            self.assertEqual(guard.admit("a", 0), 0)
            self.assertEqual(guard.admit("b", 61), 0)
            self.assertGreater(guard.admit("c", 122), 0)
            self.assertEqual(guard.admit("c", 3601), 0)

    def test_throttled_provider_cools_down(self):
        calls = []

        def respond(request):
            calls.append(request.url.host)
            return httpx.Response(429)

        async def check():
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                with patch.dict(providers.cooldowns, clear=True), patch.dict("os.environ", GROQ_API_KEY="test"):
                    for _ in range(2):
                        with self.assertRaises(providers.ProviderError):
                            await anext(providers.stream_model("groq", "test", client))
            self.assertEqual(len(calls), 1)

        asyncio.run(check())

    def test_capacity_released_after_stream(self):
        async def check():
            entered, finish = asyncio.Event(), asyncio.Event()

            async def stream(provider, prompt, client, **options):
                yield "first "
                entered.set()
                await finish.wait()
                yield "last"

            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app),
                                         base_url="http://test") as client:
                with patch.object(main, "stream_model", stream), patch.object(limits, "MAX_ACTIVE", 1):
                    first = asyncio.create_task(client.post("/chat", json={"message": "first"}))
                    await asyncio.wait_for(entered.wait(), 5)
                    try:
                        busy = await client.post("/extract", json={"text": "payment"})
                        self.assertEqual(busy.status_code, 503)
                    finally:
                        finish.set()
                        self.assertEqual((await first).text, "first last")
                    self.assertEqual((await client.post("/chat", json={"message": "next"})).status_code, 200)

        asyncio.run(check())
