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

## Text extraction (groundwork for the assistant)

On every PDF upload (documents and prescriptions) the text is read with `pypdf` and stored in `document_chunks`, in the same transaction as the upload. A PDF without readable text (for example a scan: there is no OCR) is saved normally and flagged `has_text: false`; the UI shows "No readable text". Limits: 200 pages and 500,000 characters per file. Files uploaded earlier are processed once with:

```
docker compose exec -T backend python -m app.scripts.extract_text
```

## Search in PDF text

`GET /api/search?q=...&limit=8&sort=relevance|date` returns the pieces (chunks) of **your own** PDFs that contain the words of `q`, with the document title, date and category (or the treatment name for a prescription). It uses PostgreSQL full-text search with a Romanian config that also ignores accents (`ro_unaccent`, created by migration 0006; needs the `unaccent` extension). The words are joined with OR, so a whole question works; chunks matching more words rank higher. `sort=date` puts the newest source first ("the latest value"). This is what the assistant will call; there is no LLM yet.

## Treatments API

A separate section (not a document category): treatments the person took, with dates and optional prescription PDFs (up to 10 per treatment; `MAX_FILES_PER_TREATMENT` in `services/treatments.py`).

- `POST /api/treatments` (JSON: `name`, `start_date` (not in the future), optional `end_date`, `reason`, `dose`, `doctor`, `facility`, `notes`, `had_side_effects`)
- `GET /api/treatments?status=ongoing|completed&q=...&on=YYYY-MM-DD` (`on` = what was I taking on that date); status is computed from the end date
- `GET /api/treatments/{id}`, `PATCH /api/treatments/{id}`
- `POST /api/treatments/{id}/files` (one prescription PDF per request), `GET .../files/{file_id}/download`, `DELETE .../files/{file_id}`

Same rules as documents: login, CSRF on writes, ownership checked in every query.

All document and treatment endpoints require login; writes also need the `X-CSRF-Token` header. Try it in http://localhost:8000/docs.

## Tests

```bash
docker compose exec backend python -m pytest      # backend
cd frontend && npm install && npm test            # frontend (Vitest)
```

If the frontend container was built before the test tools were added, recreate it with fresh dependencies: `docker compose up -d --build -V frontend`.

Tests use only the `myhealth_test` database (`TEST_DATABASE_URL`, created automatically if missing). A guard aborts the run if that URL is unset, is not named `myhealth_test`, or equals the development database.

Stop with `docker compose down`. Data in the `pgdata` and `uploads` volumes is kept.

**Reset everything (deletes the database and uploaded files):** `docker compose down -v`
