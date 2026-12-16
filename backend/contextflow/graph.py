import re
from django.db import transaction
from .models import KnowledgeEntity, KnowledgeRelationship, Message

TECHNOLOGIES = ("PostgreSQL", "MySQL", "React", "Vite", "Django", "FastAPI", "Spring Boot", "Redis", "Celery")


def extract_graph_from_message(message: Message) -> dict:
    """Create deduplicated entities and simple USES/MENTIONS edges from durable text."""
    owner = message.conversation.owner
    names = [name for name in TECHNOLOGIES if re.search(rf"\b{re.escape(name)}\b", message.content, re.I)]
    project = message.conversation.project.name if message.conversation.project else None
    if project:
        names.insert(0, project)
    with transaction.atomic():
        entities = []
        for name in dict.fromkeys(names):
            entity_type = "project" if name == project else "technology"
            entity, _ = KnowledgeEntity.objects.get_or_create(owner=owner, name=name, entity_type=entity_type)
            entity.source_messages.add(message)
            entities.append(entity)
        if project and len(entities) > 1:
            for technology in entities[1:]:
                KnowledgeRelationship.objects.get_or_create(
                    source=entities[0], target=technology, relationship_type="USES",
                    defaults={"confidence": 0.65},
                )
    return {"entities": len(entities), "relationships": max(0, len(entities) - 1)}
