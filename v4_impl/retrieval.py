from store import Store
from vectors import HashingEmbedder, cosine


class QueryBuilder:
    def from_diff(self, diff_text):
        return [line[1:].strip() for line in diff_text.splitlines()
                if line.startswith("+") and not line.startswith("+++") and line[1:].strip()]

    def from_message(self, text):
        return [part.strip() for part in text.splitlines() if part.strip()]

    def from_doc(self, text):
        return [part.strip() for part in text.split("\n\n") if part.strip()]


class Retriever:
    def __init__(self, store=None, embedder=None):
        self.store = store or Store()
        self.embedder = embedder or HashingEmbedder()

    def retrieve(self, query, k=3, scope=None, min_score=0.2):
        vector = self.embedder.embed(query)
        candidates = []
        for decision in self.store.list_decisions():
            if scope and decision.scope and decision.scope != scope:
                continue
            score = cosine(vector, self.embedder.embed(decision.statement))
            if score >= min_score:
                candidates.append((decision, round(score, 3)))
        return sorted(candidates, key=lambda item: -item[1])[:k]
