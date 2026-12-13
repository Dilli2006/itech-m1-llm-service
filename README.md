# Language Lab · Chat with a document

Ask questions about the public NIST AI Risk Management Framework reading packet. Open **Document**, select **Core functions**, and follow a page citation to check the quoted evidence. Ask a follow-up in the same tab, or ask an unrelated question to see the abstention path.

[Document reader](https://dilli-itech-m1-chat.vercel.app) · [Render API explorer](https://dilli-m1-llm-service-3vib.onrender.com/docs#/default/answer_answer_post) · [Reading packet](corpus/AI-RMF-Reader.pdf) · [30 golden questions](golden.json) · [Evaluation report](report.md)

## Project layout

Run commands from the repository root. The API entry point is `main:app`. The submission files remain at [golden.json](golden.json) and [report.md](report.md).

| Folder | Contents |
|---|---|
| [chat-page](chat-page/) | Vercel frontend |
| [corpus](corpus/) | Public PDFs, index and reranker |
| [tools](tools/) | Local ingestion, calibration and latency benchmark |
| [tests](tests/) | M1 and M2 regression checks |
| [evidence](evidence/) | CI screenshots, evaluation data and notes |
| [docs](docs/) | Original [M1 plan](docs/Plan.md) |

After rebuilding the index, run `python -m tools.calibrate` to fit its gate. Keep local reports in `output/pdf/`. Git ignores this folder.

## How a question becomes an answer

```mermaid
flowchart LR
  PDF[Public PDF] --> P[Text / table / scan parser]
  P --> C[Page-labelled chunks]
  C --> I[Offline LSA embeddings and index]
  Q[Question and optional history] --> W[Rewrite follow-up]
  W --> H[BM25 + vector search]
  I --> H
  H --> F[RRF top 20]
  F --> R[TinyBERT rerank top 5]
  R --> G{Evidence above gate?}
  G -->|No| U[I don't know]
  G -->|Yes| A[Provider fallback]
  A --> V[Validate quote and attach page]
```

The reading packet contains 15 selected physical pages from [NIST AI 100-1](https://doi.org/10.6028/NIST.AI.100-1). Citations use the page number in the linked packet. Original PDF page numbers are recorded in [parser-results.json](corpus/parser-results.json). The last page is an image-only rendering of NIST Appendix D for a reproducible scan test. Tables on packet pages 12–14 are selected page excerpts of longer NIST tables. Each excerpt occupies one complete chunk. The parser retains section, page, document and review status on each chunk. Titles containing fewer than three letters are marked `needs a person to check`.

## Parser comparison on the laptop

| Page type | Tool | Observed output | Limitation / choice |
|---|---|---|---|
| Text, packet p.1 | PyMuPDF | 461 whitespace-delimited words | Preserved reading order. Wrapped words need dehyphenation. Selected. |
| Text, p.1 | pdfplumber | 285 whitespace-delimited words | Joined words affected token boundaries in this PDF. |
| Table, pp.12–14 | pdfplumber default table detector | 0, 0 and 0 detected grids | Visible table content was available as text. Automatic grid parsing missed all three. |
| Table, pp.12–14 | PyMuPDF | Detected 1, 0 and 1 grids | A detector alone missed MAP. The selected parser uses caption and column geometry to keep the complete excerpt together. |
| Scan, p.15 | Native PDF text extraction | 0 words | Image-only page. |
| Scan, p.15 | RapidOCR | 370 words; character similarity 0.9957 | Compared with the original searchable Appendix D after line-wrap normalization. |
| Scan, p.15 | Gemini vision | 368 words; character similarity 0.9984 | Selected transcription. All ten numbered attributes are present; formatting differs, including a Markdown heading. |

`python -m tools.ingest` creates the packet and replaces the corpus index locally. Install `requirements-ingest.txt` in a separate environment. Ordinary passages use 120 words with a 30-word overlap. The small checked-in index includes the learned vocabulary and projection so document and query embeddings use the same model. The production service never parses a user-supplied PDF or downloads model weights. The public [FlashRank TinyBERT checkpoint](https://huggingface.co/prithivida/FlashRank) scores query/passage pairs on CPU.

## API contract

```json
{"question":"Name the four core functions.","history":[]}
```

Send this body to `POST /answer`. A supported response has `answer`, `found: true`, and citations with `source`, `page` and a verbatim `quote`. Page labels are assigned by the server. The backend discards a claim whose quote or passage ID cannot be verified. A low rerank score returns the specified abstention before answer generation. Conversation rewrites use the router before retrieval. HTTP 503 indicates provider unavailability. The reader reuses its random session ID for a five-minute cache keyed by rewritten question and client scope. API clients can opt into that cache with a random 32-hex-character `X-Chat-Session`.

## Evaluation and deployment

Run `python -m pytest -q` and `python eval.py` with the runtime requirements, pytest and provider environment configured. The full run writes per-question observations and a comparison across five configurations. The CI command is `python eval.py --n 10 --min-score 0.70`. A score below 70% returns exit code 1. The ten cases cover all four question types and include a history-dependent question. Runtime credentials belong in Render's environment and encrypted GitHub Actions secrets. The Render Blueprint specifies a checks-pass deployment trigger. On the free single-worker service, admission limits and cache state reset on restart; use shared state before increasing worker count. Public document questions and supplied history can be sent to configured model providers. Keep private material out of this demo.

### Week 1 regression

Explicit impossible English calendar dates and ISO dates are rejected before inference. A single payment keeps the original API shape. Multiple payments use a `payments` array, and unnamed payers have a null name. Ambiguous dates and holidays remain as written. The original worksheet reports describe the earlier deployment.

### Monday reading

Anthropic distinguishes fixed workflows from agents that choose their own steps. This project uses a fixed workflow: only a known corpus is searchable, the server owns the citation mapping, and an evidence gate can stop generation. [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)

## Lab 1 service

A small FastAPI server streams chat answers and extracts payment details from free text. Both endpoints try Gemini, Groq, and NVIDIA in that order. Open the server root for interactive API documentation.

[Try the live API](https://dilli-m1-llm-service-3vib.onrender.com/docs) · [Check service health](https://dilli-m1-llm-service-3vib.onrender.com/health)

[Open the bonus chat page](https://dilli-itech-m1-chat.vercel.app). The Vercel build reads the public backend address from `RENDER_URL`. The backend permits browser requests from this page through `CHAT_PAGE_ORIGIN`.

## Run locally

Use Python 3.12. Set the three variables listed in `.env.example` outside the working tree. Keep credentials out of synced folders. To choose a different model, set `GEMINI_MODEL`, `GROQ_MODEL`, or `NVIDIA_MODEL`.

On Windows the credentials live outside OneDrive at `%LOCALAPPDATA%\ITECH-M1-Secrets\service.env`. Local startup reads that file when the repository has no `.env`. Render reads its configured service environment.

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

One uncached request per provider on 6 December 2026. All three answered “In one sentence, what is an embedding?” Elapsed time includes the connection and the complete streamed response. Run `python -m tools.benchmark` to repeat.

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

On Windows use `--env-file "$env:LOCALAPPDATA\ITECH-M1-Secrets\service.env"` in PowerShell.

## Render

The Blueprint configures a free Python web service and checks `/health`. Supply the three provider keys as secret environment variables during setup. [Deploy this repository on Render](https://render.com/deploy?repo=https://github.com/Dilli2006/itech-m1-llm-service).


## Evaluation and CI evidence

| Measure | Vector baseline | Full pipeline |
|---|---:|---:|
| Correct answers | 30/30 | 27/30 |
| Expected page cited | 24/24 | 21/24 |
| Correct abstentions | 6/6 | 6/6 |
| Median latency | 1.10 s | 1.01 s |

[Five runs and failure analysis](report.md) · [Raw results](evidence/eval-results.json)

The live API returned all four Core functions with a page 9 quotation. The M1 extraction retest rejected 30 February 2026 with HTTP 422.

[Passing run, 90%](https://github.com/Dilli2006/itech-m1-llm-service/actions/runs/49098395418)

![Passing evaluation](evidence/green.png)

[Deliberately broken prompt, 20%](https://github.com/Dilli2006/itech-m1-llm-service/actions/runs/49098458828) · [Restored passing run](https://github.com/Dilli2006/itech-m1-llm-service/actions/runs/49129354015)

![Evaluation blocked by the score threshold](evidence/red.png)
