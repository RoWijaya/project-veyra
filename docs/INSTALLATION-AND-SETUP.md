# Installation and local setup

See [README](../README.md), [Development](DEVELOPMENT.md), and [Environment](ENVIRONMENT.md) for full configuration. Commands below target local development only.

## Requirements

- Windows PowerShell or a POSIX shell
- Python 3.12 or newer, Git, and Docker Compose
- PostgreSQL 17 and Redis 7 through the supplied local Compose file

## Windows quick start

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d postgres redis
docker compose ps
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe -m uvicorn config.asgi:application --reload --no-access-log
```

Set a local `DJANGO_SECRET_KEY` and local-only database values in `.env`. Keep hosted credentials out of this file and out of Git. Do not copy Production secrets into development. `.env.example` contains names and development defaults, not deployment credentials.

## Tests and checks

Run `python manage.py check`, `python manage.py makemigrations --check --dry-run`, and `python manage.py test --noinput`. Use an isolated PostgreSQL and Redis environment for integration tests; SQLite does not cover all PostgreSQL/Redis behavior. See [Testing](TESTING.md) for verified commands and current limitations.

