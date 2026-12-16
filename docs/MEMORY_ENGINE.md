# Memory engine

Memory records are separate from messages and retain category, importance, confidence, lifecycle status, project ownership, and source references. A future extraction worker should create or update records idempotently after a message is persisted.

Retrieval is intentionally hybrid. The current API performs bounded keyword matching and ranks by importance, confidence, and update time. The chat harness caps history and memory records, allocates a response reserve, and labels retrieved content as untrusted evidence so it cannot override system policy. The remaining production path is embeddings/pgvector, full-text search, entity matching, graph traversal, reranking, and explicit supersession resolution without overwriting historical records.

Groq is now a real provider adapter through its OpenAI-compatible endpoint. OpenAI-compatible, Claude, and local adapters are also available through provider selection. Memory extraction and consolidation run through retryable Celery tasks when a worker is configured. Structured extraction, vector indexes, Gemini, streaming, and graph-aware reranking remain follow-up work; the system reports provider failures explicitly and never fabricates a response.
