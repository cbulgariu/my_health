# MyHealth

Personal medical document manager (learning project). See `specs.txt`.

Stack: React + TypeScript + Vite, FastAPI, PostgreSQL, Docker Compose.

## Setup

Prerequisite: Docker with Compose.

```bash
cp .env.example .env     # then set a real POSTGRES_PASSWORD (and the same one in DATABASE_URL)
docker compose up --build
```

- Frontend: http://localhost:5173 (create an account or sign in with Google, then upload PDFs per category)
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

## Google Sign-In

Uses Google Identity Services (ID-token flow). There is **no client secret**; only the public client ID is needed.

1. In [Google Cloud Console](https://console.cloud.google.com/): create/select a project.
2. **APIs & Services → OAuth consent screen**: configure it (External). While in *Testing*, add your Google account under *Test users*. Only basic sign-in scopes (openid, email, profile) are used. No Gmail scopes.
3. **Credentials → Create credentials → OAuth client ID → Web application**.
4. Under **Authorized JavaScript origins** add `http://localhost:5173`. Leave redirect URIs empty.
5. Put the client ID in `.env` as `GOOGLE_CLIENT_ID` (the frontend receives it as `VITE_GOOGLE_CLIENT_ID` through Compose), then `docker compose up -d`.

## Documents API

PDF only, up to `MAX_UPLOAD_MB` (default 10). Files are stored in the `uploads` Docker volume under random names; metadata is in PostgreSQL.

- `POST /api/documents` (multipart: `category` = `lab_test` | `consultation` | `imaging`, `file`, `title` and `document_date` (required, not in the future), optional `facility`, `doctor`, `notes`)
- `GET /api/documents?category=...&q=...`: newest document date first; `q` searches title, clinic, doctor, notes and filename
- `PATCH /api/documents/{id}`: edit title, date, clinic, doctor or notes (never the PDF itself)
- `GET /api/documents/{id}/download`

All require login; `POST` and `PATCH` also need the `X-CSRF-Token` header. Try it in http://localhost:8000/docs.

## Tests

```bash
docker compose exec backend python -m pytest      # backend
cd frontend && npm install && npm test            # frontend (Vitest)
```

If the frontend container was built before the test tools were added, recreate it with fresh dependencies: `docker compose up -d --build -V frontend`.

Tests use only the `myhealth_test` database (`TEST_DATABASE_URL`, created automatically if missing). A guard aborts the run if that URL is unset, is not named `myhealth_test`, or equals the development database.

Stop with `docker compose down`. Data in the `pgdata` and `uploads` volumes is kept.

**Reset everything (deletes the database and uploaded files):** `docker compose down -v`
