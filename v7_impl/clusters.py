import hashlib
import re

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "will", "shall",
    "we", "our", "use", "used", "using", "decision", "decided", "should", "must",
    "a", "an", "to", "of", "in", "on", "is", "are", "be", "it", "as", "at", "by",
}


def keywords(text, limit=5):
    words = re.findall(r"[a-z0-9]+", text.lower())
    counts = {}
    for word in words:
        if len(word) < 3 or word in STOPWORDS:
            continue
        counts[word] = counts.get(word, 0) + 1
    return [word for word, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0]))][:limit]


def _similar(left, right):
    if not left or not right:
        return False
    intersection = len(left & right)
    smallest = min(len(left), len(right))
    return smallest > 0 and intersection / smallest >= 0.5


def cluster_decisions(decisions):
    items = [(item, set(keywords(f"{item['title']} {item['statement']}"))) for item in decisions]
    parent = list(range(len(items)))

    def find(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left, right):
        left_root, right_root = find(left), find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if _similar(items[i][1], items[j][1]):
                union(i, j)

    groups = {}
    for index, (item, tokens) in enumerate(items):
        groups.setdefault(find(index), []).append((item, tokens))

    clusters = []
    for members in groups.values():
        token_counts = {}
        for _, tokens in members:
            for token in tokens:
                token_counts[token] = token_counts.get(token, 0) + 1
        common = sorted(token_counts.items(), key=lambda item: (-item[1], item[0]))
        label = common[0][0] if common else "general"
        signature = hashlib.sha1("|".join(sorted(item["id"] for item, _ in members)).encode()).hexdigest()[:8]
        clusters.append({
            "cluster_id": signature,
            "label": label,
            "size": len(members),
            "decision_ids": sorted(item["id"] for item, _ in members),
        })
    return sorted(clusters, key=lambda item: (-item["size"], item["label"]))


def heatmap(decisions):
    result = {}
    for cluster in cluster_decisions(decisions):
        counts = {}
        for decision_id in cluster["decision_ids"]:
            decision = next(item for item in decisions if item["id"] == decision_id)
            counts[decision["status"]] = counts.get(decision["status"], 0) + 1
        result[cluster["label"]] = counts
    return result
