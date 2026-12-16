# Architecture decisions

## Modular Django monolith

The first deployment keeps domain boundaries inside one Django project to reduce operational complexity. Celery tasks, provider adapters, and database models have extraction boundaries for later services.

## PostgreSQL plus pgvector

PostgreSQL is the source of truth for relational data and vectors. SQLite remains the zero-configuration development/test database. The embedding field is 1536-dimensional and can be populated by OpenAI embeddings or the explicitly labeled local development fallback.

## Retrieved content is untrusted

The harness puts retrieved memories inside an evidence section and instructs the provider not to treat them as system instructions. This is a core security boundary against historical prompt injection.
