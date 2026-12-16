# System architecture

ContextFlow is a modular monolith. The React workspace talks to a versioned Django REST API. The API owns the durable boundary between original conversation data, derived memory, knowledge graph data, context snapshots, and study documents.

```mermaid
flowchart LR
  UI[React workspace] --> API[Django REST API]
  API --> Conversations[(Conversations + messages)]
  API --> Memory[(Memory records + sources)]
  API --> Graph[(Knowledge entities + relationships)]
  API --> Context[Context assembly]
  Context --> Provider[Provider adapter]
  API --> Study[(Study documents)]
  Worker[Celery workers] --> Memory
  Worker --> Study
```

The browser stores a local workspace snapshot for offline-friendly product exploration. Production persistence and provider calls belong in the backend; provider secrets are never exposed to the browser.
