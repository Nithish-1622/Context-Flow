import uuid
from django.conf import settings
from django.db import models
from pgvector.django import HnswIndex, VectorField

class TimeStampedModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        abstract = True

class Project(TimeStampedModel):
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    architecture = models.TextField(blank=True)
    technology_stack = models.JSONField(default=list, blank=True)
    decisions = models.JSONField(default=list, blank=True)
    tasks = models.JSONField(default=list, blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="contextflow_projects", null=True)

class Conversation(TimeStampedModel):
    title = models.CharField(max_length=200, default="New conversation")
    project = models.ForeignKey(Project, on_delete=models.SET_NULL, null=True, blank=True, related_name="conversations")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="contextflow_conversations", null=True)
    archived_at = models.DateTimeField(null=True, blank=True)

class Message(TimeStampedModel):
    ROLE_CHOICES = [("user", "User"), ("assistant", "Assistant"), ("system", "System")]
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    content = models.TextField()
    parent = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="branches")
    token_count = models.PositiveIntegerField(default=0)

class MemoryRecord(TimeStampedModel):
    CATEGORY_CHOICES = [("semantic", "Semantic"), ("episodic", "Episodic"), ("procedural", "Procedural"), ("summary", "Summary")]
    STATUS_CHOICES = [("active", "Active"), ("superseded", "Superseded"), ("archived", "Archived")]
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="contextflow_memories", null=True)
    project = models.ForeignKey(Project, on_delete=models.SET_NULL, null=True, blank=True, related_name="memories")
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="semantic")
    title = models.CharField(max_length=200)
    content = models.TextField()
    importance = models.FloatField(default=0.5)
    confidence = models.FloatField(default=0.5)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="active")
    expires_at = models.DateTimeField(null=True, blank=True)
    last_accessed_at = models.DateTimeField(null=True, blank=True)
    embedding = VectorField(dimensions=1536, null=True, blank=True)
    supersedes = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="superseded_by")
    class Meta:
        indexes = [
            HnswIndex(
                name="memory_embedding_hnsw",
                fields=["embedding"],
                m=16,
                ef_construction=64,
                opclasses=["vector_cosine_ops"],
            )
        ]

class MemorySource(models.Model):
    memory = models.ForeignKey(MemoryRecord, on_delete=models.CASCADE, related_name="sources")
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="memory_sources")

class MemoryAuditLog(TimeStampedModel):
    memory = models.ForeignKey(MemoryRecord, on_delete=models.CASCADE, related_name="audit_logs")
    action = models.CharField(max_length=30)
    details = models.JSONField(default=dict)

class KnowledgeEntity(TimeStampedModel):
    ENTITY_TYPES = [("project", "Project"), ("technology", "Technology"), ("concept", "Concept"), ("decision", "Decision"), ("task", "Task")]
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True)
    name = models.CharField(max_length=180)
    entity_type = models.CharField(max_length=20, choices=ENTITY_TYPES)
    source_messages = models.ManyToManyField(Message, blank=True, related_name="knowledge_entities")

class KnowledgeRelationship(TimeStampedModel):
    source = models.ForeignKey(KnowledgeEntity, on_delete=models.CASCADE, related_name="outgoing")
    target = models.ForeignKey(KnowledgeEntity, on_delete=models.CASCADE, related_name="incoming")
    relationship_type = models.CharField(max_length=40)
    confidence = models.FloatField(default=0.5)

class StudyDocument(TimeStampedModel):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True)
    project = models.ForeignKey(Project, on_delete=models.SET_NULL, null=True, blank=True, related_name="documents")
    title = models.CharField(max_length=200)
    subject = models.CharField(max_length=200)
    content = models.JSONField(default=dict)

class DocumentVersion(TimeStampedModel):
    document = models.ForeignKey(StudyDocument, on_delete=models.CASCADE, related_name="versions")
    version = models.PositiveIntegerField()
    content = models.JSONField(default=dict)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["document", "version"], name="unique_document_version")]

class ContextSnapshot(TimeStampedModel):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="context_snapshots")
    query = models.TextField()
    selected_memories = models.JSONField(default=list)
    token_budget = models.PositiveIntegerField(default=32000)
    tokens_used = models.PositiveIntegerField(default=0)
    retrieval_latency_ms = models.FloatField(default=0)
