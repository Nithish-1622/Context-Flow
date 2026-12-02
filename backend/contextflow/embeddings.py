import hashlib
import math
import os
import re
from dataclasses import dataclass

from django.conf import settings
from django.db import connection
from django.db.models import Q
from django.utils import timezone

from .models import KnowledgeEntity, KnowledgeRelationship, MemoryRecord


@dataclass(frozen=True)
class EmbeddingResult:
    vector: list[float]
    provider: str


class EmbeddingError(RuntimeError):
    pass


def _local_vector(text: str, dimensions: int = 1536) -> list[float]:
    """Deterministic offline vector for development; never presented as model semantics."""
    vector = [0.0] * dimensions
    tokens = re.findall(r"[a-z0-9_]+", text.lower())
    for token in tokens:
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:4], "big") % dimensions
        vector[index] += 1.0
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def embed_text(text: str) -> EmbeddingResult:
    provider = os.getenv("EMBEDDING_PROVIDER")
    key = os.getenv("EMBEDDING_API_KEY") or os.getenv("OPENAI_API_KEY")
    if not provider:
        provider = "openai-compatible" if key else "local"

    if provider == "local":
        if not settings.DEBUG:
            raise EmbeddingError("Local hash embeddings are available only in DEBUG mode.")
        return EmbeddingResult(_local_vector(text), "local-hash-development")
    if provider != "openai-compatible":
        raise EmbeddingError(f"Unsupported embedding provider: {provider}")

    model = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
    base_url = os.getenv("EMBEDDING_BASE_URL")
    try:
        from openai import OpenAI, OpenAIError
        client = OpenAI(
            api_key=key or "not-required",
            base_url=base_url,
            timeout=float(os.getenv("EMBEDDING_TIMEOUT_SECONDS", "20")),
            max_retries=2,
        )
        response = client.embeddings.create(
            model=model,
            input=text,
            dimensions=1536,
        )
        vector = response.data[0].embedding
        if len(vector) != 1536:
            raise EmbeddingError(
                f"Embedding model {model} returned {len(vector)} dimensions; expected 1536."
            )
        return EmbeddingResult(vector, f"openai-compatible:{model}")
    except EmbeddingError:
        raise
    except OpenAIError as exc:
        raise EmbeddingError(f"Embedding request failed: {exc}") from exc


def _terms(text: str) -> set[str]:
    stop_words = {"about", "after", "before", "from", "have", "that", "this", "what", "when", "where", "which", "with"}
    return {
        term for term in re.findall(r"[a-z0-9_]+", text.lower())
        if len(term) > 2 and term not in stop_words
    }


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if not left_norm or not right_norm:
        return 0.0
    return max(0.0, min(1.0, dot / (left_norm * right_norm)))


def _graph_candidates(queryset, query, candidate_limit):
    owner_ids = list(queryset.values_list("owner_id", flat=True).distinct())
    if not owner_ids:
        return set(), set()

    entity_scope = Q(owner_id__in=[owner_id for owner_id in owner_ids if owner_id is not None])
    if None in owner_ids:
        entity_scope |= Q(owner__isnull=True)
    query_terms = _terms(query)
    if not query_terms:
        return set(), set()

    owned_entities = KnowledgeEntity.objects.filter(entity_scope)
    entity_filter = Q()
    for term in query_terms:
        entity_filter |= Q(name__icontains=term)
    matching = list(owned_entities.filter(entity_filter).order_by("id")[:100])
    if not matching:
        return set(), set()

    matching_ids = {entity.id for entity in matching}
    relationships = KnowledgeRelationship.objects.filter(
        Q(source_id__in=matching_ids, target__in=owned_entities)
        | Q(target_id__in=matching_ids, source__in=owned_entities)
    )
    related_ids = set()
    for relationship in relationships:
        if relationship.source_id in matching_ids:
            related_ids.add(relationship.target_id)
        if relationship.target_id in matching_ids:
            related_ids.add(relationship.source_id)
    related_ids -= matching_ids

    direct_messages = owned_entities.filter(
        id__in=matching_ids
    ).values_list("source_messages__id", flat=True)
    related_messages = owned_entities.filter(
        id__in=related_ids
    ).values_list("source_messages__id", flat=True)
    direct_memories = set(
        queryset.filter(sources__message_id__in=direct_messages)
        .values_list("id", flat=True)[:candidate_limit]
    )
    related_memories = set(
        queryset.filter(sources__message_id__in=related_messages)
        .values_list("id", flat=True)[:candidate_limit]
    )
    return direct_memories, related_memories


def retrieve_memories(query: str, queryset, limit: int = 8):
    result = embed_text(query)
    candidate_limit = min(max(limit * 5, 50), 200)
    candidates = {}

    if connection.vendor == "postgresql":
        from pgvector.django import CosineDistance
        semantic_candidates = queryset.exclude(embedding__isnull=True).annotate(
            _semantic_distance=CosineDistance("embedding", result.vector)
        ).order_by("_semantic_distance")[:candidate_limit]
        for memory in semantic_candidates:
            candidates.setdefault(memory.id, memory)
    else:
        semantic_candidates = queryset.exclude(embedding__isnull=True).order_by(
            "-importance", "-confidence", "-updated_at"
        )[:candidate_limit]
        for memory in semantic_candidates:
            candidates.setdefault(memory.id, memory)

    terms = _terms(query)
    keyword_filter = Q()
    for term in terms:
        keyword_filter |= Q(title__icontains=term) | Q(content__icontains=term)
    if terms:
        for memory in queryset.filter(keyword_filter).order_by(
            "-importance", "-confidence", "-updated_at"
        )[:candidate_limit]:
            candidates.setdefault(memory.id, memory)

    direct_memory_ids, related_memory_ids = _graph_candidates(
        queryset, query, candidate_limit
    )
    if direct_memory_ids or related_memory_ids:
        for memory in queryset.filter(
            Q(id__in=direct_memory_ids) | Q(id__in=related_memory_ids)
        ):
            candidates.setdefault(memory.id, memory)

    if not candidates:
        return [], f"hybrid:{result.provider}"

    weights = settings.CONTEXTFLOW_RETRIEVAL_WEIGHTS
    now = timezone.now()
    if connection.vendor == "postgresql":
        for memory in candidates.values():
            distance = getattr(memory, "_semantic_distance", None)
            memory._contextflow_semantic_score = max(0.0, 1.0 - float(distance)) if distance is not None else 0.0
    else:
        for memory in candidates.values():
            memory._contextflow_semantic_score = (
                _cosine_similarity(result.vector, memory.embedding)
                if memory.embedding else 0.0
            )

    ranked = []
    for memory in candidates.values():
        memory_terms = _terms(f"{memory.title} {memory.content}")
        keyword_score = len(terms & memory_terms) / len(terms) if terms else 0.0
        age_days = max(0.0, (now - memory.updated_at).total_seconds() / 86400)
        recency_score = math.exp(-age_days / 90)
        score = (
            weights["semantic"] * memory._contextflow_semantic_score
            + weights["keyword"] * keyword_score
            + weights["entity"] * float(memory.id in direct_memory_ids)
            + weights["relationship"] * float(memory.id in related_memory_ids)
            + weights["importance"] * max(0.0, min(1.0, memory.importance))
            + weights["confidence"] * max(0.0, min(1.0, memory.confidence))
            + weights["recency"] * recency_score
        )
        ranked.append((score, memory))
    ranked.sort(key=lambda item: (item[0], item[1].updated_at), reverse=True)
    return [memory for _, memory in ranked[:limit]], f"hybrid:{result.provider}"
