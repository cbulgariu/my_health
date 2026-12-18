# MyHealth

Personal medical document manager (learning project). See `specs.txt`.

Stack: React + TypeScript + Vite, FastAPI, PostgreSQL, Docker Compose.

## Setup

Prerequisite: Docker with Compose.

```bash
cp .env.example .env     # then set a real POSTGRES_PASSWORD (and the same one in DATABASE_URL)
docker compose up --build
```

- Frontend: http://localhost:5173
- API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/api/health

Create/update the database schema (run after the stack is up, and after pulling new migrations):

```bash
docker compose exec backend alembic upgrade head
```

New migration after changing `backend/app/models.py` (`-u` avoids root-owned files):

```bash
docker compose exec -u $(id -u):$(id -g) backend alembic revision --autogenerate -m "describe change"
```

Stop with `docker compose down`. Data in the `pgdata` and `uploads` volumes is kept.

**Reset everything (deletes the database and uploaded files):** `docker compose down -v`
