import json
import os

import httpx
from dotenv import load_dotenv

load_dotenv()

MODELS = {
    "gemini": "gemini-3.5-flash-lite",
    "groq": "openai/gpt-oss-20b",
    "nvidia": "nvidia/nemotron-3.5-bolt-e4b",
}
ENDPOINTS = {
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "nvidia": "https://integrate.api.nvidia.com/v1/chat/completions",
}


class ProviderError(Exception):
    pass


def model_name(provider):
    return os.getenv(f"{provider.upper()}_MODEL") or MODELS[provider]


async def stream_model(provider, prompt):
    key = os.getenv(f"{provider.upper()}_API_KEY")
    if not key:
        raise ProviderError("missing key")
    model = model_name(provider)
    if provider == "gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse"
        headers = {"x-goog-api-key": key}
        payload = {"contents": [{"parts": [{"text": prompt}]}],
                   "generationConfig": {"maxOutputTokens": 2048}}
    else:
        url = ENDPOINTS[provider]
        headers = {"Authorization": f"Bearer {key}"}
        payload = {"model": model, "stream": True, "max_tokens": 2048,
                   "messages": [{"role": "user", "content": prompt}]}
        if provider == "groq" and model.startswith("openai/gpt-oss"):
            payload["reasoning_effort"] = "low"

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(45, connect=8)) as client:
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
    except httpx.HTTPStatusError as exc:
        raise ProviderError(f"HTTP {exc.response.status_code}") from None
    except (httpx.RequestError, ValueError, TypeError, AttributeError) as exc:
        raise ProviderError(type(exc).__name__) from None
