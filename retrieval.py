"""Offline corpus embeddings and bounded CPU retrieval for the M2 reader."""
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import re

import numpy as np

ROOT = Path(__file__).resolve().parent / "corpus"
INDEX = ROOT / "index"
MODEL = ROOT / "reranker" / "ms-marco-TinyBERT-L-2-v2"
STOP = set("a an the to is are of and or in on for what which how does do with by it its as from be can should who that this their".split())


def tokens(text):
    return [x for x in re.findall(r"[a-z]+|[0-9]+(?:\.[0-9]+)*", text.lower()) if x not in STOP]


def normalize(a):
    return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-9)


def index_chunks(chunks):
    """Fit a corpus-specific latent semantic embedding model; save its query projection."""
    docs = [Counter(tokens(r["section"] + " " + r["text"])) for r in chunks]
    vocab = sorted(set().union(*(c.keys() for c in docs)))
    lookup = {w: i for i, w in enumerate(vocab)}
    tf = np.zeros((len(docs), len(vocab)), dtype=np.float32)
    for row, counts in enumerate(docs):
        for term, count in counts.items():
            tf[row, lookup[term]] = count
    idf = (1 + np.log((1 + len(docs)) / (1 + (tf > 0).sum(axis=0)))).astype("float32")
    matrix = normalize(np.log1p(tf) * idf)
    _, _, vt = np.linalg.svd(matrix, full_matrices=False)
    projection = vt[:min(96, len(chunks))]
    INDEX.mkdir(exist_ok=True)
    np.save(INDEX / "vectors.npy", normalize(matrix @ projection.T), allow_pickle=False)
    np.savez_compressed(INDEX / "embedding.npz", projection=projection, idf=idf)
    (INDEX / "chunks.json").write_text(json.dumps(chunks, ensure_ascii=False), encoding="utf-8")
    (INDEX / "vocab.json").write_text(json.dumps(vocab), encoding="utf-8")


class Search:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.chunks = json.loads((INDEX / "chunks.json").read_text(encoding="utf-8"))
        self.vocab = {w: i for i, w in enumerate(json.loads((INDEX / "vocab.json").read_text()))}
        with np.load(INDEX / "embedding.npz", allow_pickle=False) as model:
            self.proj, self.idf = model["projection"], model["idf"]
        self.vec = np.load(INDEX / "vectors.npy", allow_pickle=False)
        self.counts = [Counter(tokens(r["section"] + " " + r["text"])) for r in self.chunks]
        self.lengths = np.array([c.total() for c in self.counts])
        self.df = Counter(w for c in self.counts for w in c)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        opts.inter_op_num_threads = 1
        self.ranker = ort.InferenceSession(str(next(MODEL.glob("*.onnx"))), opts, providers=["CPUExecutionProvider"])
        self.encoder = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
        self.encoder.enable_truncation(max_length=512)
        self.encoder.enable_padding()

    def retrieve(self, question, variant="improved"):
        words = Counter(tokens(question))
        q = np.zeros(len(self.vocab), dtype=np.float32)
        bm = np.zeros(len(self.chunks))
        for w, n in words.items():
            if w not in self.vocab:
                continue
            q[self.vocab[w]] = np.log1p(n)
            freq = np.array([c[w] for c in self.counts])
            bm += np.log1p((len(bm)-self.df[w]+0.5)/(self.df[w]+0.5)) * freq * 2.5 / (freq + 1.5 * (.25 + .75*self.lengths/self.lengths.mean()))
        sims = self.vec @ normalize((q*self.idf) @ self.proj.T)
        vector_ids = np.argsort(-sims, kind="stable")[:20]
        if variant == "baseline":
            return [(self.chunks[i], float(sims[i])) for i in vector_ids[:5]]
        fused = Counter()
        for ranking in (vector_ids, np.argsort(-bm, kind="stable")[:20]):
            for rank, i in enumerate(ranking, 1):
                fused[int(i)] += 1/(60+rank)
        ids = [i for i, _ in fused.most_common(20)]
        if variant == "hybrid":
            return [(self.chunks[i], fused[i]) for i in ids[:5]]
        batch = self.encoder.encode_batch([(question, self.chunks[i]["section"]+" "+self.chunks[i]["text"]) for i in ids])
        inputs = {"input_ids": [e.ids for e in batch], "attention_mask": [e.attention_mask for e in batch],
                  "token_type_ids": [e.type_ids for e in batch]}
        scores = self.ranker.run(None, {x.name: np.asarray(inputs[x.name], dtype=np.int64) for x in self.ranker.get_inputs()})[0].ravel()
        return [(self.chunks[ids[j]], float(scores[j])) for j in np.argsort(-scores)[:5]]


@lru_cache(maxsize=1)
def search():
    return Search()
