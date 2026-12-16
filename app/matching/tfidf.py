"""TF-IDF cosine similarity - a lexical SUPPORTING signal (distinct from Sentence-BERT semantics)."""
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer


def tfidf_similarities(query_text: str, doc_texts):
    """Cosine similarity (0-1) between query_text and each doc, vectorised on the shared corpus."""
    docs = list(doc_texts)
    if not docs or not (query_text or "").strip():
        return [0.0] * len(docs)
    try:
        vec = TfidfVectorizer(stop_words="english", sublinear_tf=True, ngram_range=(1, 2), min_df=1)
        m = vec.fit_transform([query_text] + [d or "" for d in docs])
    except ValueError:  # empty vocabulary
        return [0.0] * len(docs)
    q = m[0]
    sims = (m[1:] @ q.T).toarray().ravel()
    return [float(max(0.0, min(1.0, x))) for x in np.nan_to_num(sims)]
