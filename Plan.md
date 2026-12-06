# Assignment 2 plan — Build an LLM service (Milestone M1)

**Deadline** Monday, 7 December 2026 at 8:00 AM. M1 is worth 5% of the final score, and the live Render URL counts toward it.

**Goal** Build a FastAPI backend that streams chat answers, extracts structured payment data, switches providers when one fails, and reuses saved answers for repeated questions.

## Six-hour work plan

| Time | Work | Check before moving on |
| --- | --- | --- |
| Hour 1 | Set up a GitHub repo, a FastAPI app in `main.py`, and `requirements.txt`. Load provider keys from environment variables. Implement a router that tries Gemini first, then Groq, then NVIDIA. | Test each provider individually. Simulate Gemini failing before an answer starts and confirm Groq answers. Repeat with both Gemini and Groq unavailable and confirm NVIDIA answers. |
| Hour 2 | Build `POST /chat` to accept a message and stream the answer as it arrives. Cache completed answers by request so a repeat can be served locally. | Send a prompt and watch text arrive incrementally. Send the identical request again and confirm from the server logs that it makes no provider call. |
| Hour 3 | Build `POST /extract` to turn payment text into JSON with `name`, `amount`, and `date`. Validate the response fields. Benchmark all three providers and record the results in the README. | For “Rahul paid 500 rupees on 3 Dec”, check that the response contains Rahul, the number 500, and the date 3 Dec. |
| Hour 4 | Write a Dockerfile that installs the dependencies and starts the server. Build the image and run it locally with the keys supplied at runtime. Push the code, Dockerfile, and README to GitHub. | Call both endpoints on the local container. Check the pushed files for accidental credentials. |
| Hour 5 | Deploy the GitHub repo as a free Render Web Service using the Python runtime and settings below. | Call both endpoints through the public Render URL. Allow time for an idle service to wake up. Push any fixes and verify the deployed version again. |
| Hour 6 | Study embeddings and chunking for Monday. | Explain how embeddings help find passages with similar meanings. Split a sample paragraph into chunks and explain how chunk size and overlap affect what each chunk preserves. |

## README latency table

Send the same prompt directly to each provider with the cache bypassed. Time each request from sending the prompt to receiving the complete answer. Record the model identifier and measured seconds. If a request fails, record the error and retry before submission.

| Provider | Model tested | Time to complete answer (seconds) |
| --- | --- | --- |
| Gemini | gemini-3.5-flash-lite | 0.69 |
| Groq | openai/gpt-oss-20b | 0.57 |
| NVIDIA | nvidia/nemotron-3.5-bolt-e4b | 0.94 |

## Render settings

| Setting | Value |
| --- | --- |
| Service and instance | Web Service, Free |
| Runtime | Python |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn main:app --host 0.0.0.0 --port $PORT` |
| Environment | Set the three provider keys in Render using the names the app reads. |

If Render asks for a credit card, contact the instructor on Discord before entering card details. For a deployment blocker, share the error message on Discord with any credentials removed.

## Submission checklist

Ready to submit: [public repository](https://github.com/Dilli2006/itech-m1-llm-service), [live Render service](https://dilli-m1-llm-service-3vib.onrender.com), and [README with measured latency](https://github.com/Dilli2006/itech-m1-llm-service#measured-latency). The live API passed chat, cache, and extraction checks. The Docker image built and ran on [GitHub Actions](https://github.com/Dilli2006/itech-m1-llm-service/actions/runs/47621257785). A local Docker runtime was unavailable.

- [ ] Submit the GitHub repository link after pushing all code and the locally tested Dockerfile.
- [ ] Submit the live Render URL after checking both endpoints.
- [ ] Include the README with measured latency for Gemini, Groq, and NVIDIA.

## Optional bonus after M1 is deployed

- [x] Create a [Vercel chat page](https://dilli-itech-m1-chat.vercel.app) with a text box, a Send button, and a streamed answer.
- [x] Read the Render URL from a Vercel environment variable. Keep provider keys on the backend and restrict FastAPI CORS to the Vercel page's origin.
- [ ] Display “Waking up the server, please wait” during the first request. Test the page against the live backend, then include the Vercel URL in the submission.
