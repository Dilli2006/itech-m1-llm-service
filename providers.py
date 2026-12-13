import json
import os
from pathlib import Path
from contextvars import ContextVar
from time import monotonic

import httpx
from dotenv import load_dotenv

if os.getenv("RENDER") != "true":
    env_file = Path(__file__).with_name(".env")
    if os.name == "nt" and os.getenv("LOCALAPPDATA") and not env_file.is_file():
        env_file = Path(os.environ["LOCALAPPDATA"]) / "ITECH-M1-Secrets" / "service.env"
    load_dotenv(env_file, interpolate=False)

MODELS = {
    "gemini": "gemini-3.5-flash-lite",
    "groq": "openai/gpt-oss-20b",
    "nvidia": "nvidia/nemotron-3.5-bolt-e4b",
}
ENDPOINTS = {
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "nvidia": "https://integrate.api.nvidia.com/v1/chat/completions",
}
cooldowns = {}
usage_log = ContextVar("usage_log", default=None)


class ProviderError(Exception):
    pass


def model_name(provider):
    return os.getenv(f"{provider.upper()}_MODEL") or MODELS[provider]


def make_client():
    return httpx.AsyncClient(timeout=httpx.Timeout(20, connect=5), trust_env=False,
                             limits=httpx.Limits(max_connections=4, max_keepalive_connections=4))


async def stream_model(provider, prompt, client, *, instruction=None, output_limit=2048):
    if cooldowns.get(provider, 0) > monotonic():
        raise ProviderError("provider cooling down")
    key = os.getenv(f"{provider.upper()}_API_KEY")
    if not key:
        raise ProviderError("missing key")
    model = model_name(provider)
    usage_entry = {"provider": provider, "model": model, "input": None, "output": None}
    if provider == "gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse"
        headers = {"x-goog-api-key": key}
        payload = {"contents": [{"parts": [{"text": prompt}]}],
                   "generationConfig": {"maxOutputTokens": output_limit}}
        if instruction:
            payload["systemInstruction"] = {"parts":[{"text":instruction}]}
    else:
        url = ENDPOINTS[provider]
        headers = {"Authorization": f"Bearer {key}"}
        payload = {"model": model, "stream": True, "max_tokens": output_limit,
                   "messages": [{"role": "user", "content": prompt}]}
        if provider == "groq" and model.startswith("openai/gpt-oss"):
            payload["reasoning_effort"] = "low"
        if instruction:
            payload["messages"].insert(0, {"role":"system","content":instruction})
        if provider == "groq":
            payload["stream_options"] = {"include_usage": True}

    try:
        async with client.stream("POST", url, headers=headers, json=payload) as response:
            response.raise_for_status()
            emitted = False
            finished = False
            async for line in response.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                event = json.loads(data)
                usage = event.get("usageMetadata") or event.get("usage") or (event.get("x_groq") or {}).get("usage")
                meter = usage_log.get()
                if usage and meter is not None:
                    usage_entry = {"provider": provider, "model": model,
                                   "input": usage.get("promptTokenCount", usage.get("prompt_tokens", 0)),
                                   "output": usage.get("totalTokenCount", usage.get("total_tokens", 0)) -
                                             usage.get("promptTokenCount", usage.get("prompt_tokens", 0))}
                if "error" in event:
                    raise ProviderError("upstream stream error")
                if provider == "gemini":
                    for choice in event.get("candidates", []):
                        for part in choice.get("content", {}).get("parts", []):
                            if part.get("text") and not part.get("thought"):
                                emitted = True
                                yield part["text"]
                        finished |= choice.get("finishReason") == "STOP"
                else:
                    for choice in event.get("choices", []):
                        content = choice.get("delta", {}).get("content")
                        if content:
                            emitted = True
                            yield content
                        finished |= choice.get("finish_reason") == "stop"
            if not (emitted and finished):
                raise ProviderError("incomplete response")
            if usage_log.get() is not None:
                usage_log.get().append(usage_entry)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (401, 403, 429) or exc.response.status_code >= 500:
            cooldowns[provider] = monotonic() + 30
        raise ProviderError(f"HTTP {exc.response.status_code}") from None
    except httpx.TransportError as exc:
        cooldowns[provider] = monotonic() + 15
        raise ProviderError(type(exc).__name__) from None
    except (httpx.RequestError, ValueError, TypeError, AttributeError) as exc:
        raise ProviderError(type(exc).__name__) from None
