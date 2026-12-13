FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py providers.py limits.py retrieval.py rag.py ./
COPY corpus/index ./corpus/index
COPY corpus/reranker/ms-marco-TinyBERT-L-2-v2 ./corpus/reranker/ms-marco-TinyBERT-L-2-v2
USER nobody
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --limit-concurrency 64 --no-access-log --no-server-header"]
