# mini_rag.py
# Ultra-simple RAG using keyword matching (no libraries needed)

import os

class MiniRAG:
    def __init__(self, folder="sample_kb"):
        self.kb = {}
        if not os.path.exists(folder):
            print("Knowledge base folder missing!")
            return
        for filename in os.listdir(folder):
            if filename.endswith(".txt"):
                with open(os.path.join(folder, filename), "r", encoding="utf-8") as f:
                    self.kb[filename] = f.read()

    def retrieve(self, query):
        best_file = None
        best_score = 0

        for filename, text in self.kb.items():
            score = sum(1 for word in query.lower().split() if word in text.lower())
            if score > best_score:
                best_score = score
                best_file = filename

        if best_file is None:
            return None, "No relevant info found."

        return best_file, self.kb[best_file]
