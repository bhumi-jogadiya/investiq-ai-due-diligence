"""Hybrid search: BM25 + FAISS vectors, merged with Reciprocal Rank Fusion, then reranked."""
import logging
import re
from functools import lru_cache

import faiss
import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

from . import config

log = logging.getLogger("investiq")


def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in ENGLISH_STOP_WORDS]


@lru_cache(maxsize=1)
def load_models():
    """Return (embedder, reranker); either is None if it cannot be loaded."""
    if not config.USE_LOCAL_MODELS:
        return None, None
    try:
        from sentence_transformers import CrossEncoder, SentenceTransformer
        return SentenceTransformer(config.EMBEDDING_MODEL), CrossEncoder(config.RERANKER_MODEL)
    except Exception as exc:      # not installed, or no network for the first download
        log.warning("Using TF-IDF fallback, models unavailable: %s", exc)
        return None, None


class HybridIndex:
    def __init__(self, texts: list[str]):
        self.texts = texts
        self.tokens = [tokenize(t) or ["_"] for t in texts]
        self.bm25 = BM25Okapi(self.tokens)
        self.embedder, self.reranker = load_models()
        if self.embedder:
            self.backend = "sentence-transformers + cross-encoder"
            vectors = self.embedder.encode(texts, normalize_embeddings=True)
        else:
            self.backend = "tf-idf/LSA fallback (no reranker)"
            self.tfidf = TfidfVectorizer(tokenizer=tokenize, token_pattern=None, lowercase=False)
            matrix = self.tfidf.fit_transform(texts)
            dims = min(128, matrix.shape[0] - 1, matrix.shape[1] - 1)
            self.svd = TruncatedSVD(dims, random_state=0).fit(matrix) if dims >= 2 else None
            vectors = self.svd.transform(matrix) if self.svd else matrix.toarray()
        vectors = np.ascontiguousarray(vectors, dtype="float32")
        faiss.normalize_L2(vectors)
        self.index = faiss.IndexFlatIP(vectors.shape[1])   # inner product of unit vectors = cosine
        self.index.add(vectors)

    def keyword(self, query: str, n: int) -> list[int]:
        q = set(tokenize(query))
        scores = self.bm25.get_scores(list(q))
        return [int(i) for i in np.argsort(-scores) if q & set(self.tokens[i])][:n]

    def vector(self, query: str, n: int) -> list[int]:
        if self.embedder:
            v = self.embedder.encode([query], normalize_embeddings=True)
        else:
            v = self.tfidf.transform([query])
            v = self.svd.transform(v) if self.svd else v.toarray()
        v = np.ascontiguousarray(v, dtype="float32")
        faiss.normalize_L2(v)
        scores, ids = self.index.search(v, min(n, len(self.texts)))
        return [int(i) for s, i in zip(scores[0], ids[0]) if i >= 0 and s > 1e-6]

    def search(self, query: str, k: int = 5, pool: int = 20) -> list[int]:
        fused: dict[int, float] = {}
        for ranking in (self.keyword(query, pool), self.vector(query, pool)):
            for rank, i in enumerate(ranking, start=1):
                fused[i] = fused.get(i, 0.0) + 1 / (60 + rank)     # RRF
        candidates = sorted(fused, key=fused.get, reverse=True)[:pool]
        if self.reranker and candidates:
            scores = self.reranker.predict([(query, self.texts[i]) for i in candidates])
            candidates = [c for _, c in sorted(zip(scores, candidates), key=lambda p: -p[0])]
        return candidates[:k]
