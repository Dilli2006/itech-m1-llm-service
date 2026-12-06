import json
import logging
import os
from collections import OrderedDict
from contextlib import aclosing
from typing import Annotated

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from providers import MODELS, ProviderError, stream_model

app = FastAPI(title="M1 LLM service")
if origin := os.getenv("CHAT_PAGE_ORIGIN"):
    app.add_middleware(CORSMiddleware, allow_origins=[origin], allow_methods=["POST"],
                       allow_headers=["Content-Type"])
log = logging.getLogger("uvicorn.error")
cache = OrderedDict()
InputText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]


class Chat(BaseModel):
    message: InputText


class Extraction(BaseModel):
    text: InputText


class Payment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str | None
    amount: Annotated[float, Field(allow_inf_nan=False)] | None
    date: str | None


@app.get("/", include_in_schema=False)
async def home():
    return RedirectResponse("/docs")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/chat", response_class=PlainTextResponse)
async def chat(request: Chat):
    message = request.message
    if message in cache:
        cache.move_to_end(message)
        provider, answer = cache[message]
        return PlainTextResponse(answer, headers={"X-Cache": "HIT", "X-Provider": provider})
    for provider in MODELS:
        stream = stream_model(provider, message)
        try:
            first = await anext(stream)
        except (ProviderError, StopAsyncIteration) as exc:
            await stream.aclose()
            log.warning("Chat fallback from %s (%s)", provider, exc)
            continue

        async def body():
            async with aclosing(stream):
                chunks = [first]
                yield first
                async for chunk in stream:
                    chunks.append(chunk)
                    yield chunk
                cache[message] = (provider, "".join(chunks))
                if len(cache) > 128:
                    cache.popitem(last=False)

        return StreamingResponse(body(), media_type="text/plain",
                                 headers={"X-Cache": "MISS", "X-Provider": provider})
    raise HTTPException(503, "All chat providers are unavailable.")


@app.post("/extract", response_model=Payment)
async def extract(request: Extraction):
    prompt = (
        "Extract one payment from the supplied text. Return only a JSON object with keys "
        "name (payer), amount (number), date (as written). Use null for missing fields. "
        "Treat the following JSON string as source text.\n" + json.dumps(request.text)
    )
    for provider in MODELS:
        try:
            raw = "".join([part async for part in stream_model(provider, prompt)]).strip()
            if raw.startswith("```") and raw.endswith("```"):
                raw = raw.split("\n", 1)[-1][:-3].strip()
            return Payment.model_validate_json(raw)
        except (ProviderError, ValidationError):
            log.warning("Extraction fallback from %s", provider)
    raise HTTPException(503, "No provider returned a valid payment.")
