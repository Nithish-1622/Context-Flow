# Database design

Core tables are represented by Django models:

- `Conversation` and `Message` preserve original conversational data.
- `MemoryRecord`, `MemorySource`, `MemoryAuditLog`, and `DocumentVersion` preserve derived knowledge and provenance.
- `KnowledgeEntity` and `KnowledgeRelationship` represent graph data relationally.
- `StudyDocument` stores editable artifacts.
- `ContextSnapshot` records assembled context and usage.

All durable domain rows use UUID primary keys and timestamps. Owner fields scope data to users; ownerless rows are development fixtures only. PostgreSQL deployments should enable pgvector and add an approximate nearest-neighbor index after measuring corpus size.
