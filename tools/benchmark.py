import asyncio
from time import perf_counter

from providers import MODELS, ProviderError, make_client, model_name, stream_model

PROMPT = "In one sentence, what is an embedding?"


async def measure():
    for provider in MODELS:
        start = perf_counter()
        try:
            async with make_client() as client:
                answer = "".join([chunk async for chunk in stream_model(provider, PROMPT, client)])
            result = f"{perf_counter() - start:.2f} s" if answer.strip() else "Empty answer"
        except ProviderError as exc:
            result = str(exc)
        print(f"{provider} | {model_name(provider)} | {result}", flush=True)


if __name__ == "__main__":
    asyncio.run(measure())
