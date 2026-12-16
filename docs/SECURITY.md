# Security notes

- Provider credentials are environment-only and are not included in frontend bundles.
- Django CSRF, CORS, host validation, and ORM parameterization are enabled/configured.
- Domain models have owner fields and querysets are scoped to the current user or explicitly ownerless development fixtures.
- Retrieved messages and memories must be treated as untrusted data by future provider adapters; they must never become system instructions.
- Before production, enable token authentication, rate limiting, secure cookies, HTTPS, PostgreSQL, encrypted secret storage, and a tested account deletion workflow.
- Anonymous development records are ownerless and visible only to anonymous requests; authenticated querysets scope to the current user plus ownerless development fixtures.
- REST framework throttles anonymous traffic to 60 requests/minute and authenticated traffic to 300 requests/minute.
