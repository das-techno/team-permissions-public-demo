# FastAPI Starter Template

Public demo to test GitHub team repository permissions

- **Project Slug**: `team-permissions-public-demo`
- **Package Identifier**: `team_permissions_public_demo`
- **Python**: 3.12
- **Package Manager**: uv
- **Authentication Enabled**: True
- **Multi-tenancy Enabled**: True

## Local Development

```bash
uv sync
cp .env.example .env
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

## Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

## Quality Checks & Tests

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
```
