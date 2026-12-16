"""Embedding backends.

* SBERT  : sentence-transformers all-MiniLM-L6-v2 (the primary, semantic model).
* hashing: deterministic lexical fallback (word + char n-gram hashing). It is NOT semantic; it is
           used only when SBERT cannot be loaded (e.g. offline) or in fast unit tests. The backend
           name is stored with every match result so the UI always shows what was used.
"""
import logging
import threading

import numpy as np

log = logging.getLogger(__name__)
_lock = threading.Lock()
_backend = None


class HashingEmbedder:
    name = "hashing-fallback (not semantic)"
    dim = 512

    def encode(self, texts):
        from sklearn.feature_extraction.text import HashingVectorizer
        word = HashingVectorizer(n_features=self.dim, analyzer="word", ngram_range=(1, 2), alternate_sign=False,
                                 norm="l2", stop_words="english", lowercase=True)
        m = word.transform(texts).toarray()
        n = np.linalg.norm(m, axis=1, keepdims=True)
        n[n == 0] = 1
        return (m / n).astype(float)


class SbertEmbedder:
    def __init__(self, model_name):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model_name)
        self.name = model_name.split("/")[-1]

    def encode(self, texts):
        return np.asarray(self.model.encode(list(texts), normalize_embeddings=True, show_progress_bar=False), dtype=float)


def get_embedder(config):
    """Return a process-wide embedder according to EMBEDDING_BACKEND (auto|sbert|hashing)."""
    global _backend
    mode = (config.get("EMBEDDING_BACKEND") or "auto").lower()
    with _lock:
        if _backend is not None and (_backend[0] == mode):
            return _backend[1]
        if mode == "hashing":
            emb = HashingEmbedder()
        else:
            try:
                emb = SbertEmbedder(config.get("SBERT_MODEL"))
            except Exception as exc:  # offline / not installed
                if mode == "sbert":
                    raise
                log.warning("SBERT unavailable (%s); using hashing fallback. See README for offline setup.", exc)
                emb = HashingEmbedder()
        _backend = (mode, emb)
        return emb


def reset_embedder():
    global _backend
    _backend = None
