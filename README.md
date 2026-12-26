# Sentinel

Sentinel is a Flask API foundation with environment-based configuration, SQLAlchemy database integration, and database migrations through Flask-Migrate.

The project includes an application factory, a User model, registration at `/api/register`, and JSON status endpoints at `/api/ping` and `/api/health`.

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
.\.venv\Scripts\Activate.ps1
flask run
```

Run this from the project root. Flask reads `.flaskenv` to find `sentinel:create_app`; the app defaults to the development configuration. Use `flask run --debug` to explicitly enable the debugger and automatic reload, or `python -m flask run` to use the active Python interpreter.

The development server runs at `http://127.0.0.1:5000`. Startup output includes:

```text
Loaded config: ENV_NAME=dev
```

In another PowerShell terminal, check the endpoint:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/ping
```

Expected response:

```json
{"message": "pong"}
```

## Configuration

### Environment variables

Copy `.env.example` to `.env`, set `APP_ENV=development`, and replace the placeholder `JWT_SECRET` with a random secret.
Use `DATABASE_URL` to select your database; production requires an explicit database URL.
The application loads `.env` before importing its configuration classes. Existing process environment variables take precedence. Keep `.env` out of version control.

| Variable | Purpose |
| --- | --- |
| `APP_ENV` | Selects `development`, `testing`, or `production`. Defaults to `development`. |
| `JWT_SECRET` | Signing secret for HS256 access tokens issued at login. No secret default is provided. |
| `JWT_ACCESS_TOKEN_LIFETIME_SECONDS` | Integer token lifetime in seconds. Defaults to `900` (15 minutes) in development/testing; must be explicitly configured for production. |
| `DATABASE_URL` | Sets the SQLAlchemy database URI in development and production. |

| Environment | Marker | Database behavior |
| --- | --- | --- |
| `development` | `dev` | Uses `DATABASE_URL` when present; otherwise uses `sqlite:///dev.db`. |
| `testing` | `test` | Uses a separate in-memory SQLite database: `sqlite:///:memory:`. |
| `production` | `prod` | Requires a non-empty `DATABASE_URL`; startup fails if it is missing. |

With Flask-SQLAlchemy, the relative SQLite URI `sqlite:///dev.db` resolves to `instance/dev.db`.

For a production deployment, explicitly set `APP_ENV=production`, a deployment-specific `DATABASE_URL`, and `JWT_SECRET`. The example `.env` contains a development SQLite URL, so replace it when configuring production. Install the database driver required by your chosen database. Use a production WSGI server; Flask's development server is intended for local development.

## Migrations

Run these commands from the project root with your virtual environment active and `.env` configured.

For an existing migration history, apply pending migrations:

```powershell
flask db upgrade
```

If the project has no `migrations/` directory yet, initialize it once:

```powershell
flask db init
```

After adding or changing models, ensure they are imported during app creation, generate a migration, review the generated file, and apply it:

```powershell
flask db migrate -m "Describe the schema change"
flask db upgrade
```

Commit the generated migration files alongside the model changes.

## Registration

`POST /api/register` accepts a JSON object with `Content-Type: application/json`:

```json
{
  "email": "user@example.com",
  "password": "example-password"
}
```

Both fields are required strings. Email is trimmed and lowercased before validation, lookup, and storage; it must be non-empty and contain at most 254 characters after normalization. Login applies the same email normalization, so `test@example.com` and `TEST@example.com` refer to the same account. Password must be non-empty and is preserved exactly, including whitespace.

| Status | Meaning | Error code |
| --- | --- | --- |
| `201 Created` | User created with a hashed password. | — |
| `400 Bad Request` | Missing, malformed, non-JSON, or non-object body; or invalid fields. | `VALIDATION_ERROR` |
| `409 Conflict` | Email already registered. | `EMAIL_ALREADY_EXISTS` |

Success returns only the new user's ID and stored email:

```json
{"id": 1, "email": "user@example.com"}
```

Validation and duplicate-email errors use the same shape:

```json
{"error": {"code": "EMAIL_ALREADY_EXISTS", "message": "Email is already registered."}}
```

Registration does not issue a token. Before making a request, apply migrations with `flask db upgrade`.

Example in PowerShell with the server running:

```powershell
$body = @{ email = "user@example.com"; password = "example-password" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/api/register -ContentType "application/json" -Body $body
```

## Login

`POST /api/login` accepts the same JSON `email` and `password` fields as registration. Email is trimmed and lowercased; passwords are preserved exactly.

Successful login returns `200 OK` with `{"access_token": "<JWT string>"}`. The HS256 token contains `sub` (user ID as a string), `role` (`"user"`), and `exp` (UTC expiration based on the configured lifetime). Set `JWT_SECRET` and the token lifetime before issuing tokens.

Invalid input returns `400 VALIDATION_ERROR`. Unknown emails and incorrect passwords both return `401` with `{"error": {"code": "INVALID_CREDENTIALS", "message": "Invalid email or password"}}`.

## Tests

Run the registration tests from the project root with your virtual environment active:

```powershell
python -m unittest discover -s tests -v
```

Tests use a separate in-memory SQLite database and cover successful registration, password hashing, validation errors, email length boundaries, duplicate emails, and rollback on database integrity failures.

## Project structure

```text
sentinel/
├── __init__.py       # Application factory and dotenv loading
├── config.py         # Development, testing, and production configuration
├── extensions.py     # SQLAlchemy and Flask-Migrate instances
├── models.py         # User model
├── auth/
│   └── __init__.py   # Auth blueprint and POST /api/register
└── main/
    └── __init__.py   # Main blueprint, /api/ping, and /api/health
tests/
└── test_registration.py
.env.example         # Example environment settings
.flaskenv            # Flask CLI application discovery (non-secret)
requirements.txt     # Python dependencies
```
