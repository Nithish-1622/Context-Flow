# Deployment

Development services are defined in `docker-compose.yml`: PostgreSQL/pgvector, Redis, Django, Celery worker, and Vite.

Before production:

1. Set a strong `DJANGO_SECRET_KEY`.
2. Set `DJANGO_DEBUG=false` and explicit allowed hosts.
3. Use PostgreSQL with the pgvector extension.
4. Run `python manage.py migrate`.
5. Run Django behind Gunicorn/Uvicorn and serve the frontend through Nginx.
6. Run a Celery worker and Redis with persistent operational monitoring.
7. Configure HTTPS, secure cookies, CSRF trusted origins, backups, and secret storage.

The compose file is a development foundation, not a production-ready deployment manifest.
