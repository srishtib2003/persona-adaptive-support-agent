# rag_demo.py
# Quick script: build index from a folder, query it, and optionally call OpenAI.
# Usage:
# 1) put small .txt/.md files into ./sample_kb/
# 2) run: python rag_demo.py
# 3) follow prompts

from rag_integration import RAGIndex, build_prompt, generate_with_openai, template_from_retrieved
from pathlib import Path
import os

KB_DIR = "sample_kb"
INDEX_PREFIX = "indexes/sample_kb"

def build_or_load_index():
    rag = RAGIndex()
    if Path(INDEX_PREFIX + ".index").exists():
        print("Loading existing index...")
        rag.load(INDEX_PREFIX)
        print(f"Loaded {len(rag.passages)} passages.")
    else:
        print("Building index from files in", KB_DIR)
        for p in Path(KB_DIR).glob("*"):
            if p.suffix.lower() in {".txt", ".md"}:
                text = p.read_text(encoding="utf-8")
                rag.add_document(text, source=p.name)
        rag.build_index()
        os.makedirs("indexes", exist_ok=True)
        rag.save(INDEX_PREFIX)
        print(f"Built index with {len(rag.passages)} passages and saved to {INDEX_PREFIX}.*")
    return rag

def main():
    rag = build_or_load_index()
    while True:
        q = input("\nAsk (or type exit): ").strip()
        if not q:
            continue
        if q.lower() in ("exit", "quit"):
            break
        persona_prefix = "No worries — I'll answer clearly for a new user."  # change per persona
        retrieved = rag.retrieve(q, top_k=4)
        print("\nTop sources:")
        for p, score in retrieved:
            print(f" - {p.source} (score={score:.3f})")
        # build prompt
        prompt = build_prompt(persona_prefix, q, retrieved)
        # try OpenAI if available (optional)
        try:
            # Only call if OPENAI_API_KEY is set and openai installed
            if os.getenv("OPENAI_API_KEY"):
                print("\nCalling OpenAI to generate answer...")
                ans = generate_with_openai(prompt)
            else:
                print("\nNo OpenAI key found — using template fallback.")
                ans = template_from_retrieved(persona_prefix, retrieved, q)
        except Exception as e:
            print("Generation failed:", e)
            ans = template_from_retrieved(persona_prefix, retrieved, q)
        print("\nAnswer:\n", ans)
    print("Goodbye")

if __name__ == "__main__":
    main()
