# rag_integration.py
"""
Minimal RAG helper (FAISS + sentence-transformers) + optional OpenAI generation.
Save as rag_integration.py and import in your app.

Requirements:
  pip install sentence-transformers faiss-cpu numpy
  Optional for generation: pip install openai
"""

import os
import json
from pathlib import Path
from typing import List, Tuple
from collections import namedtuple

import numpy as np
from sentence_transformers import SentenceTransformer
import faiss

# optional import for LLM generation
try:
    import openai
except Exception:
    openai = None

Passage = namedtuple("Passage", ["id", "text", "source", "start", "end"])

# -----------------------
# Config (tune if needed)
# -----------------------
EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EMBED_DIM = 384
CHUNK_SIZE = 400
CHUNK_OVERLAP = 80

# -----------------------
# RAG index class
# -----------------------
class RAGIndex:
    def __init__(self, embed_model_name: str = EMBED_MODEL, dim: int = EMBED_DIM):
        self.model = SentenceTransformer(embed_model_name)
        self.dim = dim
        self.index = None
        self.passages: List[Passage] = []

    def _chunk_text(self, text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP):
        start = 0
        L = len(text)
        chunks = []
        while start < L:
            end = min(start + chunk_size, L)
            chunk = text[start:end].strip()
            if chunk:
                chunks.append((start, end, chunk))
            start = end - overlap
            if start < 0:
                start = 0
            if start >= L:
                break
        return chunks

    def add_document(self, text: str, source: str):
        """Split document text into passages and add metadata."""
        chunks = self._chunk_text(text)
        for s, e, t in chunks:
            pid = f"{len(self.passages)}"
            self.passages.append(Passage(id=pid, text=t, source=source, start=s, end=e))

    def build_index(self, normalize: bool = True):
        """Encode passages and create FAISS index. Call after adding documents."""
        if not self.passages:
            raise RuntimeError("No passages added to index.")
        texts = [p.text for p in self.passages]
        vectors = self.model.encode(texts, show_progress_bar=True, convert_to_numpy=True)
        if normalize:
            faiss.normalize_L2(vectors)
            self.index = faiss.IndexFlatIP(self.dim)
        else:
            self.index = faiss.IndexFlatL2(self.dim)
        self.index.add(vectors)

    def save(self, path_prefix: str):
        """Save FAISS index and metadata to files (path_prefix without extension)."""
        os.makedirs(os.path.dirname(path_prefix) or ".", exist_ok=True)
        faiss.write_index(self.index, path_prefix + ".index")
        with open(path_prefix + ".meta.json", "w", encoding="utf-8") as f:
            json.dump([p._asdict() for p in self.passages], f, indent=2)

    def load(self, path_prefix: str):
        """Load FAISS index and metadata from disk."""
        self.index = faiss.read_index(path_prefix + ".index")
        with open(path_prefix + ".meta.json", "r", encoding="utf-8") as f:
            meta = json.load(f)
        self.passages = [Passage(**m) for m in meta]

    def retrieve(self, query: str, top_k: int = 5) -> List[Tuple[Passage, float]]:
        """Return list of (Passage, score) for top_k nearest neighbors."""
        if self.index is None:
            raise RuntimeError("Index not built or loaded.")
        q_vec = self.model.encode([query], convert_to_numpy=True)
        faiss.normalize_L2(q_vec)
        D, I = self.index.search(q_vec, top_k)
        results = []
        for score, idx in zip(D[0], I[0]):
            if idx < 0:
                continue
            results.append((self.passages[idx], float(score)))
        return results

# -----------------------
# Prompt builder
# -----------------------
def build_prompt(persona_prefix: str, user_message: str, retrieved: List[Tuple[Passage, float]], max_chars: int = 2000) -> str:
    """Assemble a simple prompt including persona prefix and retrieved passages."""
    retrieved = sorted(retrieved, key=lambda x: x[1], reverse=True)
    blocks = []
    chars = 0
    for p, score in retrieved:
        snippet = f"Source: {p.source}\n{p.text}\n----\n"
        if chars + len(snippet) > max_chars:
            break
        blocks.append(snippet)
        chars += len(snippet)
    context = "\n".join(blocks).strip()
    prompt = (
        f"{persona_prefix}\n\n"
        "Use the CONTEXT below to answer the user's question. If the context does not contain an answer, be honest and provide best-effort guidance.\n\n"
        f"CONTEXT:\n{context}\n\n"
        f"QUESTION: {user_message}\n\n"
        "Answer concisely and cite source filenames if used."
    )
    return prompt

# -----------------------
# Optional OpenAI call
# -----------------------
def generate_with_openai(prompt: str, model: str = "gpt-3.5-turbo", max_tokens: int = 300, temperature: float = 0.2) -> str:
    if openai is None:
        raise RuntimeError("openai package not installed.")
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY not set in environment.")
    openai.api_key = api_key
    resp = openai.ChatCompletion.create(
        model=model,
        messages=[
            {"role": "system", "content": "You are a helpful assistant that answers using provided context."},
            {"role": "user", "content": prompt}
        ],
        max_tokens=max_tokens,
        temperature=temperature
    )
    return resp["choices"][0]["message"]["content"].strip()

# -----------------------
# Simple template fallback
# -----------------------
def template_from_retrieved(persona_prefix: str, retrieved: List[Tuple[Passage, float]], user_message: str) -> str:
    if not retrieved:
        return f"{persona_prefix}\n\nI couldn't find a direct answer in the knowledge base. Can you provide more details?"
    top = retrieved[0][0]
    reply = f"{persona_prefix}\n\nAccording to {top.source}:\n{top.text}\n\nIf you want more, ask and I'll look up other docs."
    return reply
