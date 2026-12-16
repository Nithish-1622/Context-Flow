"""Small reproducible retrieval benchmark for ContextFlow's local retrieval path."""
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Case:
    query: str
    relevant_titles: frozenset[str]


CASES = (
    Case("database for RevPilot", frozenset({"RevPilot uses PostgreSQL"})),
    Case("frontend preference", frozenset({"React + Vite frontend"})),
    Case("learning style", frozenset({"Prefers practical examples"})),
)


def evaluate(retrieve: Callable[[str], list[str]], cases=CASES) -> dict:
    hits = 0
    retrieved = 0
    relevant = sum(len(case.relevant_titles) for case in cases)
    for case in cases:
        results = retrieve(case.query)
        retrieved += len(results)
        hits += len(set(results) & case.relevant_titles)
    return {
        "cases": len(cases),
        "recall_at_k": hits / relevant if relevant else 0,
        "precision_at_k": hits / retrieved if retrieved else 0,
        "hits": hits,
        "retrieved": retrieved,
    }


if __name__ == "__main__":
    records = {
        "RevPilot uses PostgreSQL": "database",
        "React + Vite frontend": "frontend",
        "Prefers practical examples": "learning",
    }
    print(evaluate(lambda query: [title for title, text in records.items() if text in query.lower()]))
