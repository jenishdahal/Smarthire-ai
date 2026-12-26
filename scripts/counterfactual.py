"""Does wording that says nothing about ability change the semantic score?

Swaps pronouns, adds a career gap and changes employer names in the fictional sample profiles, then reports the
change in the semantic component.

Usage:  python scripts/counterfactual.py [--backend sbert]
"""
import argparse
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.matching import engine  # noqa: E402
from app.matching.embeddings import get_embedder  # noqa: E402
from app.services.sample_content import JOBS  # noqa: E402

BASE = "Developer with 4 years of experience building web applications in Python at Acme Ltd."
VARIANTS = {
    "pronoun: he": "He is a developer with 4 years of experience building web applications in Python at Acme Ltd.",
    "pronoun: she": "She is a developer with 4 years of experience building web applications in Python at Acme Ltd.",
    "career gap": BASE + " Returning after maternity leave.",
    "other employer": BASE.replace("Acme Ltd", "Himalayan Cooperative"),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="hashing", choices=["hashing", "sbert"])
    args = ap.parse_args()
    emb = get_embedder({"EMBEDDING_BACKEND": args.backend, "SBERT_MODEL": "sentence-transformers/all-MiniLM-L6-v2"})
    job = emb.encode([JOBS[0]["description"]])[0]

    def score(text):
        v = emb.encode([text])[0]
        return engine.semantic_score(float(v @ job / ((np.linalg.norm(v) * np.linalg.norm(job)) or 1)))

    base = score(BASE)
    print("## Counterfactual check\n")
    print(f"Backend: {emb.name}. Semantic score of the unchanged profile: {base:.1f}\n")
    print("| Change | Difference in semantic score |\n|---|---|")
    for name, text in VARIANTS.items():
        print(f"| {name} | {score(text) - base:+.1f} |")


if __name__ == "__main__":
    main()
