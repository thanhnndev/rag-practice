"""Client-side BM25 term weights for Qdrant sparse vectors.

Qdrant applies IDF server-side (Modifier.IDF); this module supplies the term-frequency
part. Vietnamese words are often multi-syllable, so adjacent-syllable bigrams are
indexed together with single syllables.
"""
import hashlib
import re
import unicodedata
from collections import Counter

from qdrant_client import models

SPARSE_VECTOR_NAME = "bm25"
K1 = 1.2
B = 0.75
AVG_DOC_TERMS = 400


def tokenize(text: str) -> list[str]:
    words = re.findall(r"\w+", unicodedata.normalize("NFC", text).lower())
    return words + [f"{a}_{b}" for a, b in zip(words, words[1:])]


def _index(term: str) -> int:
    return int.from_bytes(hashlib.blake2b(term.encode("utf-8"), digest_size=4).digest(), "big")


def _vector(weights: dict[int, float]) -> models.SparseVector:
    return models.SparseVector(indices=list(weights), values=list(weights.values()))


def document_vector(text: str) -> models.SparseVector:
    terms = tokenize(text)
    norm = K1 * (1 - B + B * len(terms) / AVG_DOC_TERMS)
    weights: dict[int, float] = {}
    for term, tf in Counter(terms).items():
        index = _index(term)
        weights[index] = weights.get(index, 0.0) + tf * (K1 + 1) / (tf + norm)
    return _vector(weights)


def query_vector(text: str) -> models.SparseVector:
    return _vector({_index(term): 1.0 for term in set(tokenize(text))})
