from celery import shared_task
from django.db import transaction
from .models import MemoryAuditLog, MemoryRecord, MemorySource, Message
from .embeddings import embed_text
from .graph import extract_graph_from_message
from .memory_extraction import extract_facts


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def extract_memory_from_message(self, message_id: str):
    message = Message.objects.select_related("conversation", "conversation__owner", "conversation__project").get(id=message_id)
    if message.role != "user":
        return {"created": 0, "reason": "only user messages are memory sources"}
    facts, extractor = extract_facts(message.content)
    if not facts:
        return {"created": 0, "reason": "no source-grounded durable facts"}
    created_ids = []
    with transaction.atomic():
        for fact in facts:
            existing = MemoryRecord.objects.filter(
                owner=message.conversation.owner,
                project=message.conversation.project,
                title__iexact=fact["title"],
                status="active",
            ).first()
            correction = any(word in message.content.lower() for word in ("changed", "migrate", "instead", "replace", "now use", "correction"))
            superseded = None
            if existing and existing.content == fact["content"]:
                MemorySource.objects.get_or_create(memory=existing, message=message)
                MemoryAuditLog.objects.create(memory=existing, action="reconfirmed", details={"message_id": str(message.id), "extractor": extractor})
                continue
            if existing and correction:
                superseded = existing
                existing.status = "superseded"
                existing.save(update_fields=["status", "updated_at"])
            memory = MemoryRecord.objects.create(
                owner=message.conversation.owner,
                project=message.conversation.project,
                title=fact["title"],
                content=fact["content"],
                category=fact["category"],
                importance=fact["importance"],
                confidence=fact["confidence"],
                embedding=embed_text(f"{fact['title']}\n{fact['content']}").vector,
                supersedes=superseded,
            )
            MemorySource.objects.get_or_create(memory=memory, message=message)
            MemoryAuditLog.objects.create(
                memory=memory,
                action="created" if superseded is None else "superseded",
                details={"message_id": str(message.id), "evidence": fact["evidence"], "extractor": extractor},
            )
            created_ids.append(str(memory.id))
        extract_graph_from_message(message)
    return {"created": len(created_ids), "memory_ids": created_ids}


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def generate_memory_embedding(self, memory_id: str):
    memory = MemoryRecord.objects.get(id=memory_id)
    memory.embedding = embed_text(f"{memory.title}\n{memory.content}").vector
    memory.save(update_fields=["embedding", "updated_at"])
    return {"memory_id": memory_id}


@shared_task
def consolidate_memories():
    return {"archived": MemoryRecord.objects.filter(status="active", confidence__lt=0.2).update(status="archived")}
