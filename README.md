# Research OS (Knowledge Agent repository)

The repository is transitioning to a hosted research copilot for medical researchers,
delivered in three phases: cited answers from collected Papers, statistical method
recommendation, and a long-term provision.
See [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) and the confirmed
[product definition](docs/research-os-product-definition.md) for the current direction.
Research OS features are planned, not implemented; the sections below describe the
existing foundation and historical article-retrieval scope.

The historical article-retrieval goal was to find technical details in about 40 Chinese project
articles, and to show the evidence and context behind each result. For example, it
should answer "我在哪用过 RDMA？" with cited passages. If no article covers a topic,
it should say so instead of making up an answer. See
[docs/project-scope.md](docs/project-scope.md) for goals, the delivery plan, and
release criteria.

## Status

Early foundation. Article ingestion, passage search, and cited answers are
**planned but not implemented**. This is not a production release yet.

What works today:

- Password login, current-user profile, and password changes
- PostgreSQL with SQLModel and Alembic migrations
- React interface with account settings and light/dark themes
- Health endpoint, automated checks, and Docker Compose deployment config

Public registration and user administration are disabled. The only account is
created from `FIRST_SUPERUSER` / `FIRST_SUPERUSER_PASSWORD`. There is no email
recovery, so keep access to your deployment and database for account recovery.

## Tech stack

| Layer    | Tools                                                        |
| -------- | ------------------------------------------------------------ |
| Backend  | Python 3.14+, FastAPI, SQLModel, Alembic, uv                 |
| Database | PostgreSQL 18                                                |
| Frontend | React, TypeScript, Vite, Bun, Biome, Playwright              |
| Ops      | Docker Compose, Traefik, GitHub Actions, prek (pre-commit)   |

## Quickstart

Prerequisites: [Docker](https://docs.docker.com/get-docker/),
[uv](https://docs.astral.sh/uv/), and [Bun](https://bun.sh/).

```bash
# 1. Configure secrets
cp .env.example .env
#    Replace every "replace-with-..." placeholder in .env.
#    The password in DATABASE_URL must match POSTGRES_PASSWORD.
#    LLM_* point at any OpenAI-compatible chat-completions endpoint.

# 2. Start PostgreSQL
docker compose up -d db

# 3. Backend: install, migrate, create the first user, then run
cd backend
uv sync
uv run bash scripts/prestart.sh
uv run fastapi dev            # http://localhost:8000 (API docs at /docs)

# 4. Frontend (in a second terminal, from the repo root)
bun install
bun run dev                   # http://localhost:5173
```

Sign in with the `FIRST_SUPERUSER` credentials from `.env`.

To run the whole stack in containers instead, use:

```bash
docker compose run --rm backend bash scripts/prestart.sh
docker compose watch          # app at http://localhost:8000, Adminer at :8080
```

## Common tasks

| Task                         | Command                                          |
| ---------------------------- | ------------------------------------------------ |
| Backend tests (with coverage) | `cd backend && uv run bash scripts/test.sh`     |
| Backend lint / type-check    | `cd backend && uv run bash scripts/lint.sh`      |
| Backend format               | `cd backend && uv run bash scripts/format.sh`    |
| Full-stack tests in Docker   | `bash scripts/test.sh`                           |
| Frontend lint                | `bun run lint`                                   |
| Frontend E2E tests           | `bun run test` (Playwright; starts its own backend on :8001 against a fake model provider, needs the `db` container) |
| Regenerate the API client    | `bash scripts/generate-client.sh`                |
| New DB migration             | `cd backend && uv run alembic revision --autogenerate -m "..."` |
| Install git hooks            | `uv run prek install -f`                         |

## Project layout

```
backend/
  app/
    api/routes/     # login, users, utils (health) endpoints
    core/           # settings, database, security
    alembic/        # migrations
    models.py       # SQLModel tables and schemas
    crud.py
  tests/
frontend/           # React + Vite app (built output is served by FastAPI)
docs/               # project scope and design notes
scripts/            # repo-level test and codegen scripts
compose*.yml        # base, local-override, and deploy Compose files
```

## Upgrading an existing install

Run migrations before you start the app. The template cleanup migration
(`6b2c9d4e8a10_remove_demo_items`) **drops the demo `item` table and its data**.
Back it up first if it holds anything you need. User records are kept.

## Documentation

- [docs/project-scope.md](docs/project-scope.md): goals, roadmap, and acceptance criteria
- [development.md](development.md): local development, Compose files, and pre-commit hooks
- [backend/README.md](backend/README.md) and [frontend/README.md](frontend/README.md): details for each part of the app
- [deployment-docker-compose.md](deployment-docker-compose.md): self-hosted deployment with Traefik and HTTPS
- [deployment.md](deployment.md): FastAPI Cloud deployment

## License

Based on the [Full Stack FastAPI Template](https://github.com/fastapi/full-stack-fastapi-template).
The original MIT license is kept in [LICENSE](LICENSE).
