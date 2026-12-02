import math
import re
from collections import Counter

from .access import visible_decisions

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "what", "when",
    "why", "how", "did", "does", "was", "were", "are", "our", "we", "you", "about",
    "a", "an", "to", "of", "in", "on", "is", "be", "it", "as", "at", "by", "if",
}
TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text):
    return [word for word in TOKEN_RE.findall(text.lower())
            if len(word) > 2 and word not in STOPWORDS]


class BM25:
    def __init__(self, documents, k1=1.5, b=0.75):
        self.documents = documents
        self.k1 = k1
        self.b = b
        self.frequencies = [Counter(tokenize(item["search_text"])) for item in documents]
        self.lengths = [sum(freq.values()) for freq in self.frequencies]
        self.average = sum(self.lengths) / len(self.lengths) if self.lengths else 0.0
        document_frequency = Counter()
        for freq in self.frequencies:
            document_frequency.update(freq.keys())
        total = len(documents)
        self.idf = {
            term: math.log(1 + (total - count + 0.5) / (count + 0.5))
            for term, count in document_frequency.items()
        }

    def scores(self, query_tokens):
        result = {}
        for index, document in enumerate(self.documents):
            frequency = self.frequencies[index]
            length = self.lengths[index] or 1
            score = 0.0
            for token in query_tokens:
                if token not in frequency:
                    continue
                tf = frequency[token]
                denominator = tf + self.k1 * (1 - self.b + self.b * length / (self.average or 1))
                score += self.idf.get(token, 0.0) * tf * (self.k1 + 1) / denominator
            result[document["id"]] = score
        return result


def _cosine(query_tokens, document_tokens):
    query = Counter(query_tokens)
    document = Counter(document_tokens)
    if not query or not document:
        return 0.0
    dot = sum(value * document.get(token, 0) for token, value in query.items())
    query_norm = math.sqrt(sum(value * value for value in query.values()))
    document_norm = math.sqrt(sum(value * value for value in document.values()))
    return dot / (query_norm * document_norm) if query_norm and document_norm else 0.0


class Retriever:
    def __init__(self, store, user_id, workspace_id):
        self.store = store
        self.user_id = user_id
        self.workspace_id = workspace_id
        self.decisions = visible_decisions(store, user_id, workspace_id)
        self.documents = [
            {**item, "search_text": f"{item['title']} {item['statement']}"}
            for item in self.decisions
        ]
        self.bm25 = BM25(self.documents)
        self.tokens = {item["id"]: tokenize(item["search_text"]) for item in self.documents}

    def search(self, query, k=5, expand=True):
        query_tokens = tokenize(query)
        if not query_tokens or not self.documents:
            return []
        lexical = self.bm25.scores(query_tokens)
        maximum = max(lexical.values()) or 1.0
        scores = {}
        for document in self.documents:
            bm25 = lexical.get(document["id"], 0.0) / maximum
            cosine = _cosine(query_tokens, self.tokens[document["id"]])
            scores[document["id"]] = 0.7 * bm25 + 0.3 * cosine
        if expand:
            edges = self.store.list_edges(self.workspace_id)
            visible_ids = {item["id"] for item in self.decisions}
            seeds = sorted(scores, key=lambda key: -scores[key])[:k]
            for edge in edges:
                for seed in seeds:
                    if seed not in (edge["source_id"], edge["target_id"]):
                        continue
                    neighbor = (edge["target_id"] if seed == edge["source_id"]
                                else edge["source_id"])
                    if neighbor in visible_ids:
                        scores[neighbor] = max(scores.get(neighbor, 0.0),
                                               scores[seed] * 0.4 * edge["confidence"])
        ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
        by_id = {item["id"]: item for item in self.decisions}
        results = []
        for decision_id, score in ranked[:k]:
            if score <= 0:
                continue
            decision = by_id[decision_id]
            results.append({
                "id": decision["id"],
                "title": decision["title"],
                "statement": decision["statement"],
                "status": decision["status"],
                "owner": decision["owner"],
                "date": decision["date"],
                "score": round(score, 4),
            })
        return results
