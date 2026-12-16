import json
import logging
import os
import re

from .providers import ProviderError, get_provider

logger = logging.getLogger(__name__)
VALID_CATEGORIES = {"semantic", "episodic", "procedural", "summary"}


def _heuristic_facts(text: str) -> list[dict]:
    facts = []
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        if not re.search(
            r"\b(?:we|the project|I|our team)\s+(?:use|uses|prefer|prefers|decided|will use|is|changed|switched)\b",
            sentence,
            re.IGNORECASE,
        ):
            continue
        title = sentence.split(".", 1)[0].strip()[:200]
        if title:
            facts.append({
                "title": title,
                "content": sentence.strip(),
                "evidence": sentence.strip(),
                "category": "semantic",
                "importance": 0.65,
                "confidence": 0.55,
            })
    return facts[:8]


def extract_facts(text: str) -> tuple[list[dict], str]:
    """Extract facts and reject any model-generated fact without verbatim source evidence."""
    provider_name = os.getenv("MEMORY_EXTRACTION_PROVIDER", "groq")
    try:
        provider = get_provider(provider_name)
    except ProviderError as exc:
        logger.info("Using local fact extraction because provider setup is unavailable: %s", exc)
        return _heuristic_facts(text), "heuristic"

    prompt = (
        "Extract only durable facts explicitly stated in the source. Return valid JSON only, shape "
        '{"facts":[{"title":"short stable subject","content":"normalized fact","evidence":"exact contiguous quote from source",'
        '"category":"semantic|episodic|procedural|summary","importance":0.0,"confidence":0.0}]}. '
        "Use an empty facts list if there are no durable facts. Never infer facts. Importance and confidence are between 0 and 1.\n\n"
        f"SOURCE MESSAGE:\n{text}"
    )
    try:
        result = provider.generate([{"role": "user", "content": prompt}])
        payload = json.loads(result.content)
        raw_facts = payload.get("facts")
        if not isinstance(raw_facts, list):
            raise ValueError("facts must be a JSON list")
    except (ProviderError, json.JSONDecodeError, ValueError, TypeError) as exc:
        logger.warning("Structured memory extraction failed; using evidence-matched local extraction: %s", exc)
        return _heuristic_facts(text), "heuristic-fallback"

    accepted = []
    for fact in raw_facts[:8]:
        if not isinstance(fact, dict):
            continue
        evidence = str(fact.get("evidence", "")).strip()
        title = str(fact.get("title", "")).strip()[:200]
        content = str(fact.get("content", "")).strip()
        if not evidence or evidence not in text or not title or not content:
            continue
        category = str(fact.get("category", "semantic")).lower()
        if category not in VALID_CATEGORIES:
            category = "semantic"
        try:
            importance = min(1.0, max(0.0, float(fact.get("importance", 0.5))))
            confidence = min(1.0, max(0.0, float(fact.get("confidence", 0.5))))
        except (TypeError, ValueError):
            continue
        accepted.append({
            "title": title,
            "content": content,
            "evidence": evidence,
            "category": category,
            "importance": importance,
            "confidence": confidence,
        })
    return accepted, provider.name
