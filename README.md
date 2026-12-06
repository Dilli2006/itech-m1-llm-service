# M1 LLM service

A small FastAPI server streams chat answers and extracts payment details from free text. Both endpoints try Gemini, Groq, and NVIDIA in that order. Open the server root for interactive API documentation.

[Try the live API](https://dilli-m1-llm-service-3vib.onrender.com/docs) · [Check service health](https://dilli-m1-llm-service-3vib.onrender.com/health)

[Open the bonus chat page](https://dilli-itech-m1-chat.vercel.app). The Vercel build reads the public backend address from `RENDER_URL`. The backend permits browser requests from this page through `CHAT_PAGE_ORIGIN`.

## Run locally

Use Python 3.10 or later. Copy `.env.example` to `.env` and supply the three provider keys. To choose a different model, set `GEMINI_MODEL`, `GROQ_MODEL`, or `NVIDIA_MODEL`.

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

The last 128 completed chat answers are cached in memory per server process. An identical message returns `X-Cache: HIT`. Restarting clears the cache. Chat switches providers before the first text arrives. A mid-answer failure ends the stream and leaves that partial answer out of the cache. Extraction validates the full JSON object before returning it and retries the next provider on invalid output. If every provider fails before a response is committed, the API returns HTTP 503.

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

## Render

The Blueprint configures a free Python web service and checks `/health`. Supply the three provider keys as secret environment variables during setup. [Deploy this repository on Render](https://render.com/deploy?repo=https://github.com/Dilli2006/itech-m1-llm-service).
