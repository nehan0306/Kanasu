# Kannada Anganwadi Literacy Assessment — Backend

Python + FastAPI backend for the Kannada Anganwadi Literacy Assessment App.

## Architecture Overview
- **API:** FastAPI (`/api/v1`, OpenAPI docs at `/docs` in non-production environments)
- **Database:** PostgreSQL with SQLAlchemy 2.0 and Alembic migrations
- **Async Processing:** Celery + RabbitMQ for deferred Kannada speech-to-text (STT) and evaluation
- **Audio Storage:** Private S3-compatible object storage (PostgreSQL stores metadata/object keys only)
- **Voice Integration:** Replaceable `SpeechService` and `EvaluationService` protocols under `app/voice/`

## Repository Layout
```text
app/
  main.py               # FastAPI app entrypoint & health checks
  api/v1/routes/        # Versioned REST endpoints
  core/                 # Config, security, logging
  db/                   # SQLAlchemy base & session management
  models/               # ORM models
  schemas/              # Pydantic request/response schemas
  services/             # Domain & orchestration services
  voice/                # SpeechService & EvaluationService protocols + adapters
alembic/                # Database migrations
tests/                  # Unit & API tests
```

## Local Development

1. Copy `.env.example` to `.env` and adjust values if needed:
   ```bash
   cp .env.example .env
   ```
2. Start local backing services (PostgreSQL, RabbitMQ, MinIO):
   ```bash
   docker compose up -d
   ```
3. Install dependencies in a virtual environment:
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   pip install -e ".[dev]"
   ```
4. Run the API server:
   ```bash
   uvicorn app.main:app --reload
   ```
5. Run tests:
   ```bash
   pytest
   ```
