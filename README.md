# Sentinel

Sentinel is a Flask API foundation with environment-based configuration, SQLAlchemy database integration, and database migrations through Flask-Migrate.

The project currently includes an application factory and a simple `/api/ping` endpoint for checking that the app is running.

## Getting started

From the project root, create a virtual environment and install the dependencies. These commands use PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

If you already have a virtual environment or `.env` file, keep your existing setup and skip the corresponding creation step.

Edit `.env` and replace the placeholder `JWT_SECRET` with a random secret. You can generate one with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Keep `.env` private. It is excluded from version control.

## Running locally

```powershell
$env:APP_ENV = "development"
python -m flask --app sentinel:create_app run --debug
```

The development server runs at `http://127.0.0.1:5000`. Startup output includes:

```text
Loaded config: ENV_NAME=dev
```

In another PowerShell terminal, check the endpoint:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/ping
```

Expected response:

```text
pong
```

## Configuration

The application loads `.env` before importing its configuration classes. Existing process environment variables take precedence over values in `.env`.

| Variable | Purpose |
| --- | --- |
| `APP_ENV` | Selects `development`, `testing`, or `production`. Defaults to `development`. |
| `JWT_SECRET` | Supplies the `JWT_SECRET` config value. JWT authentication endpoints are not implemented yet. |
| `DATABASE_URL` | Sets the SQLAlchemy database URI in development and production. |

| Environment | Marker | Database behavior |
| --- | --- | --- |
| `development` | `dev` | Uses `DATABASE_URL` when present; otherwise uses `sqlite:///dev.db`. |
| `testing` | `test` | Uses a separate in-memory SQLite database: `sqlite:///:memory:`. |
| `production` | `prod` | Requires a non-empty `DATABASE_URL`; startup fails if it is missing. |

With Flask-SQLAlchemy, the relative SQLite URI `sqlite:///dev.db` resolves to `instance/dev.db`.

For a production deployment, explicitly set `APP_ENV=production`, a deployment-specific `DATABASE_URL`, and `JWT_SECRET`. The example `.env` contains a development SQLite URL, so replace it when configuring production. Install the database driver required by your chosen database. Use a production WSGI server; Flask's development server is intended for local development.

## Database migrations

Flask-Migrate is initialized by the application factory. When you add database models, make sure they are imported during app creation so SQLAlchemy can discover them.

Initialize the migration directory once:

```powershell
python -m flask --app sentinel:create_app db init
```

Generate a migration after changing models, review it, and apply it:

```powershell
python -m flask --app sentinel:create_app db migrate -m "Describe the schema change"
python -m flask --app sentinel:create_app db upgrade
```

Commit the generated migration files alongside the model changes.

## Project structure

```text
sentinel/
├── __init__.py       # Application factory and dotenv loading
├── config.py         # Development, testing, and production configuration
├── extensions.py     # SQLAlchemy and Flask-Migrate instances
└── main/
    └── __init__.py   # Main blueprint and /api/ping endpoint
.env.example         # Example environment settings
requirements.txt     # Python dependencies
```
