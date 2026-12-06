# M1 LLM service

A small FastAPI server streams chat answers and extracts payment details from free text. Both endpoints try Gemini, Groq, and NVIDIA in that order. Open the server root for interactive API documentation.

[Try the live API](https://dilli-m1-llm-service-3vib.onrender.com/docs) · [Check service health](https://dilli-m1-llm-service-3vib.onrender.com/health)

[Open the bonus chat page](https://dilli-itech-m1-chat.vercel.app). The Vercel build reads the public backend address from `RENDER_URL`. The backend permits browser requests from this page through `CHAT_PAGE_ORIGIN`.

## Run locally

Use Python 3.10 or later. Copy `.env.example` to `.env` and supply the three provider keys. To choose a different model, set `GEMINI_MODEL`, `GROQ_MODEL`, or `NVIDIA_MODEL`.

On this Windows laptop the credentials live outside OneDrive at `%LOCALAPPDATA%\ITECH-M1-Secrets\service.env`. Local startup reads that file when the repository has no `.env`. Render reads its configured service environment.

```sh
python -m pip install -r requirements.txt
python -m uvicorn main:app --port 8000
```

Open [the local API explorer](http://localhost:8000/docs) to try either request.

| Method and path | Example JSON body | Response |
| --- | --- | --- |
| `POST /chat` | `{"message":"What is an embedding?"}` | Plain text streamed as the model generates it. Headers identify the provider and cache status. |
| `POST /extract` | `{"text":"Rahul paid 500 rupees on 3 Dec"}` | `{"name":"Rahul","amount":500,"date":"3 Dec"}`. Missing fields use JSON null. |
| `GET /health` | None | `{"status":"ok"}` |

Chat caches up to 128 completed answers. Each entry is reusable for five minutes by the same session and client network address. The demo generates a random session per page load. API clients can retain the session cookie or send a random 32-character lowercase hexadecimal `X-Chat-Session`. Repeating a message within the session returns `X-Cache: HIT`. Extraction results are never cached.

Chat falls back before the first text arrives. A mid-answer failure ends the stream and leaves the partial answer out of the cache. Extraction retries the next provider on invalid output. Unavailable or throttled providers get a short cooldown. If all providers fail before a response starts, the API returns HTTP 503.

## Public demo limits

Both endpoints share rolling limits of 10 POST requests per client network address per minute, 40 per service per minute, and 300 per service per hour. HTTP 429 includes `Retry-After`. Four simultaneous requests can use the model routes. When all four slots are occupied, new requests receive HTTP 503 immediately. Each body is limited to 64 KiB and 10 seconds to upload. Processing and streaming have a combined 90-second deadline.

The single Render worker owns these counters and the pooled provider connections. Restarts reset the counters. The hourly cap counts requests, and one request can try up to three providers. Shared networks share the client rate limit. Distributed traffic can still exhaust the demo's common allowance. Scaling to multiple workers or instances requires a shared quota store first. Use provider-side spending limits when enabling paid model usage.

## Measured latency

One uncached request per provider on 6 December 2026. All three answered “In one sentence, what is an embedding?” Elapsed time includes the connection and the complete streamed response. Run `python benchmark.py` to repeat.

| Provider | Model | Time to complete answer |
| --- | --- | ---: |
| Gemini | `gemini-3.5-flash-lite` | 0.69 s |
| Groq | `openai/gpt-oss-20b` | 0.57 s |
| NVIDIA | `nvidia/nemotron-3.5-bolt-e4b` | 0.94 s |

## Docker

```sh
docker build -t m1-llm-service .
docker run --rm --env-file .env -p 8000:8000 m1-llm-service
```

On this laptop use `--env-file "$env:LOCALAPPDATA\ITECH-M1-Secrets\service.env"` in PowerShell.

## Render

The Blueprint configures a free Python web service and checks `/health`. Supply the three provider keys as secret environment variables during setup. [Deploy this repository on Render](https://render.com/deploy?repo=https://github.com/Dilli2006/itech-m1-llm-service).
