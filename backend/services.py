"""Local retrieval, dependency impact and optional Ollama assistance."""
import os
import re
import httpx
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

def dependency_impact(edges: list[dict], changed_service: str) -> list[str]:
    graph = {}
    for edge in edges:
        graph.setdefault(edge["provider"], set()).add(edge["consumer"])
    seen, queue = set(), [changed_service]
    while queue:
        node = queue.pop(0)
        for child in graph.get(node, set()):
            if child not in seen and child != changed_service:
                seen.add(child); queue.append(child)
    return sorted(seen)

def retrieve(query: str, documents: list[dict], limit: int = 4) -> list[dict]:
    if not documents:
        return []
    corpus = [d["text"] for d in documents]
    try:
        matrix = TfidfVectorizer(stop_words="english").fit_transform(corpus + [query])
        scores = cosine_similarity(matrix[-1], matrix[:-1]).flatten()
        ranked = sorted(range(len(documents)), key=lambda i: float(scores[i]), reverse=True)
        return [{**documents[i], "score": round(float(scores[i]), 4)} for i in ranked[:limit] if scores[i] > 0]
    except ValueError:
        return []

async def ask_ollama(prompt: str) -> str | None:
    base = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    model = os.getenv("OLLAMA_MODEL", "llama3.2")
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            response = await client.post(f"{base}/api/generate", json={"model":model,"prompt":prompt,"stream":False})
            response.raise_for_status()
            return response.json().get("response")
    except (httpx.HTTPError, ValueError):
        return None

def explain_changes(changes: list[dict], context: list[dict]) -> str:
    if not changes:
        return "No breaking changes were detected by the deterministic OpenAPI checks."
    lines = [f"{c['severity'].upper()}: {c['operation']} — {c['message']}" for c in changes]
    return "Potential integration impact:\n" + "\n".join(lines) + ("\n\nRelevant documentation: " + " ".join(d["text"][:400] for d in context) if context else "")
