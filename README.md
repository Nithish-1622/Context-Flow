# ContextFlow

ContextFlow is an intelligent memory workspace for long-running AI conversations. It keeps original conversations separate from extracted memories, shows the context used for a response, and turns learning conversations into editable study documents.

## Run the product

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

The Vite app runs at `http://localhost:5173`. Conversation edits and memories persist in the browser so the workspace remains usable without provider credentials.

### Django API

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
py manage.py migrate
py manage.py runserver
```

The API runs at `http://localhost:8000`. Copy `backend/.env.example` to `backend/.env` and add a Groq API key:

```powershell
Copy-Item backend\.env.example backend\.env
# edit backend\.env and set GROQ_API_KEY=...
```

The chat path calls Groq's OpenAI-compatible API using `openai/gpt-oss-120b` by default. Override the model with `GROQ_MODEL` in `backend/.env` if needed. Keys are never sent to the browser. Without a key, the UI shows an explicit provider configuration error rather than returning a fake answer.

Memory embeddings use the configurable OpenAI-compatible interface. Set `EMBEDDING_PROVIDER=openai-compatible`, `EMBEDDING_API_KEY`, and optionally `EMBEDDING_BASE_URL`/`EMBEDDING_MODEL` to use a hosted or local compatible service. The configured model must return 1536-dimensional vectors to match the database schema. The deterministic local hash provider is development-only and is rejected when `DJANGO_DEBUG=false`.

The backend also exposes a streaming endpoint (`/api/v1/chat/stream/`) and document export formats (`md`, `pdf`, and `docx`). Run a Celery worker alongside Django for asynchronous extraction:

```powershell
celery -A config worker --loglevel=INFO
```

### Docker Compose

For a containerized local stack with PostgreSQL/pgvector, Redis, Django/Gunicorn, Celery, and Vite:

```powershell
Copy-Item .env.example .env
# Add provider credentials to .env if you want live AI features.
docker compose up --build
```

The API is available at `http://localhost:8000` and the frontend at `http://localhost:5173`. Compose waits for PostgreSQL and Redis health before starting the API, applies database migrations at API startup, and starts the worker after the API is healthy. The example environment is for local development only; set a unique Django secret, database password, `DJANGO_DEBUG=false`, and appropriate allowed hosts before any deployment.

To run the production-style frontend behind the Nginx reverse proxy instead of the Vite dev server:

```powershell
docker compose --profile production up --build db redis backend worker web
```

Open `http://localhost:8080`; Nginx serves the built single-page app and proxies `/api/` requests, including streaming responses, to Django. Configure TLS at a trusted ingress or load balancer and use production secrets/hosts before exposing this stack.

## Architecture

- `frontend/`: React/Vite product workspace with Chat, Memory Explorer, Study, Projects, Documents, Analytics, and Settings surfaces.
- `backend/contextflow/`: Django domain models and REST endpoints for conversations, messages, projects, memories, study documents, and context assembly.
- PostgreSQL is supported through `DATABASE_URL`; SQLite is the zero-configuration development default.
- Original messages, extracted memories, relationships, study artifacts, and context snapshots have separate persistence models.

See [SYSTEM_ARCHITECTURE.md](./docs/SYSTEM_ARCHITECTURE.md) and [MEMORY_ENGINE.md](./docs/MEMORY_ENGINE.md) for the implementation boundaries and current limitations.
