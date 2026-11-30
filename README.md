# Knowledge Agent

A personal knowledge platform built with FastAPI, PostgreSQL, and React.
See [project scope](docs/project-scope.md) for retrieval goals and release criteria.
Article ingestion and search are not implemented yet.

## Included

- Password login, current-user profile, and password changes
- PostgreSQL, SQLModel, and Alembic migrations
- React interface with account settings and theme selection
- Health endpoint, automated checks, and deployment configuration

The first account is provisioned from `FIRST_SUPERUSER` and
`FIRST_SUPERUSER_PASSWORD`. Public registration and user administration are disabled.
There is no email recovery; keep access to your deployment and database for account recovery.

## Development

Copy `.env.example` to `.env` and replace all placeholder secrets.
The backend requires Python 3.14 or newer; the frontend uses Bun.
See [development.md](development.md) for setup and
[deployment-docker-compose.md](deployment-docker-compose.md) for deployment.

Run migrations before starting an existing installation. The template cleanup
migration drops the demo `item` table and its data; back it up first if it contains
anything you need. User records are preserved.

Based on the [Full Stack FastAPI Template](https://github.com/fastapi/full-stack-fastapi-template).
The original license is retained in LICENSE.
