"""Admission controls for the single-worker public demo."""
import hashlib
import ipaddress
import os
from collections import deque
from time import monotonic

import anyio
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

MAX_BODY = 65536
MAX_ACTIVE = 4
MAX_PER_CLIENT = 10
MAX_PER_MINUTE = 40
MAX_PER_HOUR = 300


def client_bucket(scope):
    peer = (scope.get("client") or ("unknown", 0))[0]
    if os.getenv("RENDER") == "true":
        # Render's public Cloudflare ingress supplies this single client address.
        peer = Headers(scope=scope).get("cf-connecting-ip", "unknown")
    try:
        address = ipaddress.ip_address(peer)
        if address.version == 6:
            address = ipaddress.ip_network((address, 64), strict=False).network_address
        peer = str(address)
    except ValueError:
        peer = "unknown"
    return hashlib.blake2s(peer.encode(), key=_salt).digest()


_salt = os.urandom(32)


class RequestLimits:
    def __init__(self, app):
        self.app = app
        self.active = 0
        self.recent = deque()
        self.hour = deque()

    def admit(self, client, now):
        while self.recent and self.recent[0][0] <= now - 60:
            self.recent.popleft()
        while self.hour and self.hour[0] <= now - 3600:
            self.hour.popleft()
        if len(self.hour) >= MAX_PER_HOUR:
            return max(1, int(self.hour[0] + 3601 - now))
        if len(self.recent) >= MAX_PER_MINUTE or sum(k == client for _, k in self.recent) >= MAX_PER_CLIENT:
            return 60
        self.recent.append((now, client))
        self.hour.append(now)
        return 0

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        started = False

        async def guarded_send(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = MutableHeaders(scope=message)
                headers["cache-control"] = "private, no-store"
                headers["x-content-type-options"] = "nosniff"
            await send(message)

        async def reject(code, detail, retry=None):
            headers = {"Retry-After": str(retry)} if retry else {}
            await JSONResponse({"detail": detail}, code, headers)(scope, receive, guarded_send)

        client = client_bucket(scope)
        retry = self.admit(client, monotonic())
        if retry:
            return await reject(429, "Request limit reached. Try again later.", retry)
        if self.active >= MAX_ACTIVE:
            return await reject(503, "Service is busy. Try again shortly.", 5)
        if Headers(scope=scope).get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return await reject(415, "Send an application/json request.")
        self.active += 1
        body_ready = False
        try:
            data = bytearray()
            with anyio.fail_after(10):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    chunk = message.get("body", b"")
                    if len(data) + len(chunk) > MAX_BODY:
                        return await reject(413, "Request body is too large.")
                    data.extend(chunk)
                    if not message.get("more_body"):
                        break

            delivered = False
            body_ready = True

            async def replay():
                nonlocal delivered
                if delivered:
                    return await receive()
                delivered = True
                return {"type": "http.request", "body": bytes(data), "more_body": False}

            scope.setdefault("state", {})["client_bucket"] = client
            with anyio.fail_after(90):
                await self.app(scope, replay, guarded_send)
        except TimeoutError:
            if started:
                raise
            await reject(504 if body_ready else 408, "Request timed out.")
        finally:
            self.active -= 1
