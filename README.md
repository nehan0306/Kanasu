# Kannada Anganwadi Literacy Assessment — Backend

Python + FastAPI backend for the Kannada Anganwadi Literacy Assessment App (**Kanasu**).

## Zero-Cost Architecture Overview
- **API:** FastAPI (`/api/v1`, OpenAPI docs at `/docs` in non-production environments)
- **Database & Job Tracking:** PostgreSQL (e.g. free **Neon** or **Supabase**) with SQLAlchemy 2.0 and Alembic migrations
- **Async Voice Processing:** FastAPI `BackgroundTasks` backed by the PostgreSQL `processing_jobs` table + `POST /api/v1/jobs/retry-pending` (no RabbitMQ/Celery broker required)
- **Audio Storage:** Private S3-compatible object storage (e.g. free **Cloudflare R2** or **Supabase Storage**; PostgreSQL stores metadata/object keys only)
- **Auth:** Free **Google Sign-In** ID token verification with PostgreSQL operator allowlist + short-lived Bearer JWTs
- **Voice Integration:** Replaceable `SpeechService` & `TextToSpeechService` protocols under `app/voice/` with **AI4Bharat (via Bhashini Dhruva API)** Kannada STT + TTS adapter

## Repository Layout
```text
app/
  main.py               # FastAPI app entrypoint & production secret guard
  api/v1/routes/        # Versioned REST endpoints
  core/                 # Config, security, logging
  db/                   # SQLAlchemy base & session management
  models/               # ORM models
  schemas/              # Pydantic request/response schemas
  services/             # Domain & orchestration services
  voice/                # SpeechService/TTS protocols + AI4Bharat/Bhashini & stub adapters
  workers/              # In-process BackgroundTasks processor & DB retry sweeper
alembic/                # Database migrations (0001-0005)
scripts/                # Operator, directory, question bank & TTS audio CLIs
tests/                  # Unit & API tests
```

## Local Development (No Docker Required)

1. Copy `.env.example` to `.env` and fill in your free PostgreSQL URL (`DATABASE_URL`), S3/R2 credentials, `GOOGLE_CLIENT_ID`, and `BHASHINI_INFERENCE_API_KEY`:
   ```bash
   cp .env.example .env
   ```
   *(Optional: if you prefer local PostgreSQL + MinIO instead of free cloud tiers, run `docker compose up -d`.)*
2. Install dependencies in a virtual environment:
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
3. Run database migrations:
   ```bash
   alembic upgrade head
   ```
4. Seed demo data:
   ```bash
   python -m scripts.seed_operator --email operator@example.com --name "Demo Operator"
   python -m scripts.seed_directory --operator-email operator@example.com
   python -m scripts.seed_question_bank
   ```
5. Run the API server:
   ```bash
   uvicorn app.main:app --reload
   ```
6. Run lint and tests:
   ```bash
   ruff check app tests scripts
   pytest -v
   ```
