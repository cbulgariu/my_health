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

On every PDF upload (documents and prescriptions) the text is read with `pypdf` and stored in `document_chunks`, in the same transaction as the upload. A PDF without readable text (for example a scan: there is no OCR) is saved normally and flagged `has_text: false`; the UI shows "No readable text". Limits: 200 pages and 500,000 characters per file. The text is read in pypdf's "layout" mode, which keeps a table row together (name, then value, then unit); the default mode could put the value glued before the name ("185LDH"), which made "LDH" unsearchable. Files uploaded earlier are processed once with the command below; add `--all` to re-read everything after the extraction changes:

```
docker compose exec -T backend python -m app.scripts.extract_text
```

## Search in PDF text

`GET /api/search?q=...&limit=8&sort=relevance|date` returns the pieces (chunks) of **your own** PDFs that contain the words of `q`, with the document title, date and category (or the treatment name for a prescription). It uses PostgreSQL full-text search (slashes count as spaces, so "GOT/AST/TGO" is three searchable names) with a Romanian config that also ignores accents (`ro_unaccent`, created by migration 0006; needs the `unaccent` extension). The words are joined with OR, so a whole question works; chunks matching more words rank higher. `sort=date` puts the newest source first ("the latest value"). This is what the assistant will call; there is no LLM yet.

## Personal assistant (backend)

`POST /api/assistant/chat` with `{"messages": [{"role": "user", "content": "..."}]}` (the whole conversation, at most 20 messages; only `user` and `assistant` roles are accepted, the last one must be from the user). The answer is streamed as one JSON object per line: `status`, `token`, then `sources` (what the agent looked at), `done`, or `error`.

A small agent runs a local model with two tools, `search_documents` (the search above) and `list_treatments`, in at most 4 rounds. The model never touches the database: tools go through the same owner-filtered services as the rest of the app, and document text is passed to the model as data, not instructions. One question is answered at a time: a second question waits its turn (up to 2 minutes) instead of failing. While the model thinks, the stream sends a `ping` line every 2 seconds; that is how the server notices that the browser has left and frees the assistant.

The model runs locally in [Ollama](https://ollama.com), so it costs nothing and your documents never leave this computer. It is optional:

```
docker compose --profile assistant up -d
docker compose exec ollama ollama pull qwen3:4b-instruct
```

### Local or online model (`LLM_MODE` in `.env`)

- `LLM_MODE=local` (default): the Ollama model above. Nothing leaves this computer.
- `LLM_MODE=online`: a stronger model from any service with an OpenAI-style chat API. Set `ONLINE_LLM_URL`, `ONLINE_LLM_API_KEY`, `ONLINE_LLM_MODEL` and **`ANON_NAMES`** (your full name and variants; `ANON_DOCTORS=true` (default `false`) also removes doctor names (lines starting with "Medic", "Dr", "Trimitator", "Trimis de", "Semnat", "Validat"), at the price of not being able to ask about doctors. `ANON_TERMS` for an address, phone...), then restart the backend (`docker compose up -d backend`). The page tells which mode is active.

Before anything is sent online, `services/privacy.py` removes: your name (any case, with or without diacritics, plus words from the account email), CNP and other long numbers (barcodes, order ids), phone numbers, emails, and the report lines about the person (Pacient, CNP, Data nașterii, Sex, Adresa, Telefon...). Lab values, units, reference ranges, dates, document titles and the laboratory are kept, because they are what the question is about. Without a known name the online mode refuses to send anything.

This is pseudonymization, not anonymity: the provider still sees your account and IP address, and values + dates + laboratory could in theory be matched with other information. Check the provider's data policy (free plans may train on data). To see exactly what would be sent for a search, without sending it:

```
docker compose exec -T backend python -m app.scripts.privacy_preview you@example.com "LDH"
```

In the app, open **Personal assistant** in the top menu. The conversation lives only in the page (it is not stored); "New conversation" clears it. Without the model running, the chat returns an `error` event saying the assistant is not running. Settings: `OLLAMA_MODEL`, `OLLAMA_URL`, `OLLAMA_NUM_CTX` (see `config.py`). The model needs roughly 4 GB of free RAM. On a 4-core CPU a first answer took 30-80 seconds (about 4 tokens per second). Use the `-instruct` variant: plain `qwen3:4b` writes out its reasoning and is far too slow. The assistant is not a doctor: answers must be checked against the original document.

## Treatments API

A separate section (not a document category): treatments the person took, with dates and optional prescription PDFs (up to 10 per treatment; `MAX_FILES_PER_TREATMENT` in `services/treatments.py`).

- `POST /api/treatments` (JSON: `name`, `start_date` (not in the future), optional `end_date`, `reason`, `dose`, `doctor`, `facility`, `notes`, `had_side_effects`)
- `GET /api/treatments?status=ongoing|completed&q=...&on=YYYY-MM-DD` (`on` = what was I taking on that date); status is computed from the end date
- `GET /api/treatments/{id}`, `PATCH /api/treatments/{id}`
- `POST /api/treatments/{id}/files` (one prescription PDF per request), `GET .../files/{file_id}/download`, `DELETE .../files/{file_id}`

`GET /api/documents/{id}/view` and `GET /api/treatments/{id}/files/{file_id}/view` return the same PDF as `/download`, but inline, so the browser shows it in its own viewer (the "Vezi" links open it in a new tab).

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

## Language

The interface is in Romanian (dates use the `ro-RO` format) and so are the assistant's answers. Error messages that come from the backend API are still in English, by decision. The name MyHealth stays as it is.
