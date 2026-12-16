# API documentation

Base URL: `/api/v1/`

| Method | Endpoint | Purpose |
|---|---|---|
| GET/POST | `/conversations/?q=...&archived=true` | Search/list active or archived conversations, or create one |
| GET/PATCH/DELETE | `/conversations/{id}/` | Read or update a conversation, including assigning an owned project |
| POST | `/conversations/{id}/archive/` | Archive a conversation |
| POST | `/conversations/{id}/restore/` | Restore an archived conversation |
| GET/POST/PATCH/DELETE | `/projects/` | List and manage projects |
| GET/POST/PATCH/DELETE | `/memory/` | Inspect and maintain active memories, including owned-project assignment |
| GET/POST/PATCH | `/study/documents/` | Persist study documents and assign them to an owned project |
| POST | `/context/assemble/` | Assemble bounded relevant memory for a query |
| GET | `/context/usage/?conversation_id={id}` | Read the latest context snapshot for a conversation |
| POST | `/chat/stream/` | Stream provider output as server-sent events (`data: {"token":"..."}`; terminates with `[DONE]`). Optional `parent_message_id` creates a preserved branch |
| POST | `/auth/register/` | Create a session-authenticated account |
| POST | `/auth/login/` | Start an authenticated session |
| POST | `/auth/logout/` | End the current session |
| GET | `/auth/profile/` | Read the current authenticated profile |
| DELETE | `/auth/delete/` | Delete the authenticated account and owned data |
| POST | `/documents/{id}/export/?export_format=md|html|pdf|docx` | Download or preview a saved study document |
| POST | `/study/documents/{id}/sections/{section_id}/regenerate/` | Version and update one study section |
| POST | `/study/generate/` | Generate and persist a structured study document with the selected provider |
| GET | `/health/` | Service health check, including whether development guest access is enabled |

Session authentication is available. Workspace data routes require an authenticated session unless `DEBUG` is enabled for local development. The API also applies anonymous and authenticated request throttles; deploy with `DEBUG=false`, configured secrets, and HTTPS.

Document exports use the latest saved Study document content. Markdown includes title/subject front matter; HTML, DOCX, and PDF preserve supported headings, code blocks, tables, lists, and inline formatting. Math expressions are retained in source form where an export format does not typeset them. PDF and DOCX include document metadata, and PDFs are page-numbered. HTML exports escape raw HTML and preview through the Study workspace.

Project records accept a description, architecture text, and string-list fields for `technology_stack`, `decisions`, and `tasks`. These details are editable and viewable from the Projects workspace.

Embedding configuration is server-side. Set `EMBEDDING_PROVIDER=openai-compatible` with `EMBEDDING_API_KEY`, and optionally `EMBEDDING_BASE_URL` and `EMBEDDING_MODEL`. Compatible models must return 1536-dimensional vectors. `EMBEDDING_PROVIDER=local` selects deterministic development-only vectors and is rejected when `DEBUG` is disabled. Hybrid retrieval combines vector similarity, keyword overlap, source-linked graph entities/relationships, importance, confidence, and recency; each contribution is adjustable with the `RETRIEVAL_WEIGHT_*` environment variables.
