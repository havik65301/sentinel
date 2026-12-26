# Sentinel

Sentinel is a Flask REST API for user accounts, JWT authentication, self-service profiles, and admin-only access, with SQLAlchemy database integration and Flask-Migrate migrations.

The application uses an app factory and separate auth and main blueprints. Users can register, log in, and read or update their own profile; admins can access an additional protected endpoint.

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

Apply the committed migrations before starting the app:

```powershell
flask db upgrade
```

## Docker Compose (Postgres)

Requires Git, Docker Desktop running Linux containers with Compose v2, and PowerShell 7.2 or newer. A host Python installation is not required for this path.

Clone the repository and run the following commands from its root:

```powershell
git clone https://github.com/havik65301/sentinel.git
cd sentinel
```

Set the two required secrets in your current terminal (these commands generate random hex strings that are safe in the database URL):

```powershell
$env:POSTGRES_PASSWORD = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
$env:JWT_SECRET = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
```

For repeat use, store these same values as `POSTGRES_PASSWORD` and `JWT_SECRET` in a private, Git-ignored project-root `.env` instead. Never commit them. Keep the database password unchanged when reusing the existing Postgres volume; changing the variable does not reset the database user's password. Keep the JWT secret unchanged if existing tokens should remain valid.

Compose sets `POSTGRES_USER=sentinel`, `POSTGRES_DB=sentinel`, and the web container's `DATABASE_URL=postgresql+psycopg://sentinel:<password>@db:5432/sentinel`. You do not need to supply `DATABASE_URL` yourself. This local stack uses the default development config and a 900-second token lifetime; `ENV_NAME` is an internal marker, not an environment variable you set. The app's config selector is `APP_ENV`, which this Compose file does not override.

Build the local image first: Compose references `sentinel-api` and does not build it automatically. Then start the services and apply migrations manually inside `web`:

```powershell
docker build -t sentinel-api .
docker compose up -d
docker compose exec web flask db upgrade
docker compose ps
```

Postgres must report healthy before web starts. Host port 8000 must be free; stop an earlier standalone Sentinel container if it already publishes that port. Postgres is available internally at `db:5432` and is not published to the host.

Verify the API:

```powershell
curl.exe -i http://localhost:8000/api/health
```

Expect `200 OK` and JSON containing `"message": "healthy"`. This endpoint checks the web app; the auth/service flow below also exercises the database.

Register a unique test account, log in, and create a service. Keep this same PowerShell terminal open so the credentials, secrets, and service ID remain available:

```powershell
$base = "http://localhost:8000"
$credentials = @{
    email = "compose-$([guid]::NewGuid().ToString('N'))@example.com"
    password = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
} | ConvertTo-Json

# Registration: 201 Created; login: 200 OK with access_token.
Invoke-RestMethod -Method Post -Uri "$base/api/register" -ContentType "application/json" -Body $credentials
$login = Invoke-RestMethod -Method Post -Uri "$base/api/login" -ContentType "application/json" -Body $credentials
$headers = @{ Authorization = "Bearer $($login.access_token)" }

# Creation: 201 Created, including id and user_id.
$body = @{ name = "Compose persistence test"; url = "https://example.test/health" } | ConvertTo-Json
$service = Invoke-RestMethod -Method Post -Uri "$base/api/services" -Headers $headers -ContentType "application/json" -Body $body
$service | ConvertTo-Json
```

Recreate the stack using the same environment values, then log in again and read the saved service:

```powershell
docker compose down
docker compose up -d

# Wait for the health request to succeed if web is still booting.
curl.exe -i "$base/api/health"
$login = Invoke-RestMethod -Method Post -Uri "$base/api/login" -ContentType "application/json" -Body $credentials
$headers = @{ Authorization = "Bearer $($login.access_token)" }
$saved = Invoke-RestMethod -Uri "$base/api/services/$($service.id)" -Headers $headers
$saved | ConvertTo-Json
if ($saved.id -ne $service.id -or $saved.user_id -ne $service.user_id -or $saved.url -ne $service.url) {
    throw "Persistence check failed"
}
```

Expect login and GET to return `200 OK`, with the same service ID, URL, owner, and creation timestamp. Migrations and data survive because Postgres stores them in the named `db-data` volume; you do not need to rerun migrations just because containers were recreated. Run `docker compose exec web flask db upgrade` again when new migrations are added.

Stop with `docker compose down`. Do not use `docker compose down -v` unless you intend to delete the database volume and all its data. For startup failures, inspect `docker compose logs web --tail 50` and `docker compose logs db --tail 50`.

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

For a production deployment, explicitly set `APP_ENV=production`, a deployment-specific `DATABASE_URL`, `JWT_SECRET`, and a positive `JWT_ACCESS_TOKEN_LIFETIME_SECONDS`. The example `.env` contains a development SQLite URL, so replace it when configuring production. Install the database driver required by your chosen database. Use a production WSGI server; Flask's development server is intended for local development.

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

## User model

`sentinel/models.py` defines the only model, `User`; there are no model relationships yet.

| Field | Type and behavior |
| --- | --- |
| `id` | Auto-incrementing integer primary key. |
| `email` | Required, unique string, maximum 254 characters; API inputs are trimmed and lowercased. |
| `password_hash` | Required string, maximum 512 characters; stores a Werkzeug password hash. |
| `role` | Required string, maximum 20 characters; defaults to `"user"` in Python and the database. |
| `created_at` | Required datetime; defaults to the database's current time at insert. |

`User.check_password()` verifies a candidate password against its stored hash. Password hashes are never included in profile responses.

## Routes

| Method | Path | Access |
| --- | --- | --- |
| `GET` | `/api/ping` | Public. |
| `GET` | `/api/health` | Public. |
| `POST` | `/api/register` | Public. |
| `POST` | `/api/login` | Public. |
| `GET` | `/api/me` | Valid JWT; returns the caller's profile. |
| `PATCH` | `/api/me` | Valid JWT; updates only the caller's email. |
| `GET` | `/api/admin/ping` | Valid JWT and current database role `"admin"`. |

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

Capture a token in PowerShell using an account you registered:

```powershell
$credentials = @{ email = "user@example.com"; password = "example-password" } | ConvertTo-Json
$login = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/api/login -ContentType "application/json" -Body $credentials
$token = $login.access_token
```

## Profile

`GET /api/me` loads the user identified by `g.current_user_id`, which is set from the validated JWT. IDs in the query string or request body cannot select another account. Success returns `200 OK` with only these fields:

```json
{"id": 1, "email": "user@example.com", "created_at": "2026-12-25T12:00:00"}
```

`PATCH /api/me` requires a JSON object containing only `email`. It applies the same normalization and length rules as registration, saves the change, and returns the same profile shape with `200 OK`. The current email is allowed. Empty objects, unknown fields, and attempts to change `id`, `role`, `password_hash`, or `created_at` return `400 VALIDATION_ERROR`; an email owned by another user returns `409 EMAIL_ALREADY_EXISTS`.

Both profile routes return `404` with `{"error": {"code": "USER_NOT_FOUND", "message": "User not found"}}` when the caller's user row no longer exists, provided the PATCH request otherwise passes validation and the duplicate-email check.

PowerShell examples using the token captured above:

```powershell
curl.exe -H "Authorization: Bearer $token" "http://127.0.0.1:5000/api/me"

'{"email":"updated@example.com"}' | curl.exe -X PATCH "http://127.0.0.1:5000/api/me" `
  -H "Authorization: Bearer $token" `
  -H "Content-Type: application/json" --data-binary '@-'
```

Use the updated email for subsequent logins; an existing valid token continues to identify the same user ID.

## Admin access

Register an account first, then promote it from a local terminal with the virtual environment active:

```powershell
flask promote-admin user@example.com
```

This CLI command is defined in `sentinel/cli.py` and registered by the app factory. It updates an existing user's database role to `"admin"`; it does not create an account or expose an HTTP endpoint.

`GET /api/admin/ping` first runs `require_auth`, then loads the caller from the database and checks `user.role == "admin"`. Success returns `200` with `{"message": "pong"}`. A regular or deleted user receives `403` with `{"error": {"code": "FORBIDDEN", "message": "Admin access required"}}`.

Login currently hardcodes the JWT's `role` claim to `"user"`, including for admins. Admin authorization uses the current database role, so promotions and demotions take effect without issuing a new token.

## Authentication and authorization

`require_auth` in `sentinel/auth/decorators.py` runs before protected route bodies. It reads `Authorization: Bearer <token>`, verifies the signature using the configured secret and only HS256, requires `sub` and `exp`, checks expiry, converts the string subject to an integer, and sets `g.current_user_id` for the request.

Missing headers, malformed tokens, invalid signatures, and invalid subjects return `401` with `{"error": {"code": "UNAUTHORIZED", "message": "A valid bearer token is required"}}`. Expired tokens return `401` with the same code and the message `"Token has expired"`. These are authentication failures; route logic does not run.

A valid token for a regular user accessing an admin route produces `403`, an authorization failure: the caller is authenticated but lacks permission.

| Route | No token | Bad or expired token | Valid regular-user token | Valid admin token |
| --- | --- | --- | --- | --- |
| `GET /api/me` | `401` | `401` | `200` | `200` |
| `PATCH /api/me` | `401` | `401` | `200` | `200` |
| `GET /api/admin/ping` | `401` | `401` | `403` | `200` |

Success statuses assume the user exists and, for PATCH, the body is valid and the email is available. Admin status is determined by the database role.

Tokens are stateless: expiry limits how long they remain usable, but deleting a client's token does not revoke other copies. No server-side token revocation or logout endpoint is implemented.

## Tests

### Replay the local CRUD audit

From the project root with the virtual environment active, run `flask db upgrade`, then `flask run` in one terminal. In another PowerShell terminal, log in with a test account using `POST /api/login`, then run:

```powershell
$env:SENTINEL_AUDIT_TOKEN = Read-Host "Paste a fresh access_token"
.\scripts\crud-audit.ps1
Remove-Item Env:SENTINEL_AUDIT_TOKEN
```

For a different port, pass `-BaseUrl http://127.0.0.1:5001`. The script uses `curl.exe`, creates one disposable service, verifies create/read/update/delete and persistence, checks pagination, missing authentication, and two validation failures, and cleans up its service. Any unexpected status or assertion fails the script. It prints responses without printing the token; no email, password, or token is committed.

The broader two-user ownership and admin checks remain documented in [the CRUD audit transcript](security/service-crud-audit.txt). This replay script covers a smaller single-user subset.

### Automated tests

Run the test suite from the project root with your virtual environment active:

```powershell
python -m unittest discover -s tests -v
```

Tests use a separate in-memory SQLite database. Coverage includes registration, password verification, JWT issuance and validation, expiry errors, profile isolation and updates, field allowlists, duplicate emails, database rollback, CLI promotion, and admin access with authentication checked before authorization.

## Project structure

```text
sentinel/
├── __init__.py       # Application factory and dotenv loading
├── cli.py            # Local promote-admin command
├── config.py         # Development, testing, and production configuration
├── extensions.py     # SQLAlchemy and Flask-Migrate instances
├── models.py         # User model
├── auth/
│   ├── __init__.py   # Auth blueprint: registration and login
│   └── decorators.py # require_auth JWT verification
└── main/
    └── __init__.py   # Status, profile, and admin routes
migrations/          # Versioned database schema migrations
tests/
├── test_auth.py
├── test_cli.py
├── test_login.py
├── test_profile.py
└── test_registration.py
.env.example         # Example environment settings
.flaskenv            # Flask CLI application discovery (non-secret)
requirements.txt     # Python dependencies
```
