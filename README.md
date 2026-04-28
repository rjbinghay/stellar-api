# Stellar API

This is the Stellar API backend rebuilt using a standard Flask project layout.

## Project Layout

```text
stellar-api/
  app/
    __init__.py          # Creates and configures the Flask app
    auth.py              # Login-token checking helpers
    config.py            # Environment-based settings
    extensions.py        # Flask extensions, such as the database
    models.py            # Database tables
    auth_services.py     # Authentication and token logic
    games_client.py      # RAWG API requests
    games_mapper.py      # Maps RAWG payloads into models
    games_service.py     # Game and genre refresh/query logic
    user_service.py      # User and auth workflow helpers
    routes/
      health.py          # /health route
      games.py           # /rawg routes
      users.py           # /users and /auth routes
  run.py                 # Local development entry point
  wsgi.py                # Deployment and alternate local entry point
  requirements.txt       # Python packages to install
  .env.example           # Example environment variables
```

## How To Run

Open PowerShell in this folder:

```powershell
cd C:\Users\rjbin\OneDrive\Python\stellar-api
```

Create a virtual environment:

```powershell
python -m venv .venv
```

Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install the packages:

```powershell
pip install -r requirements.txt
```

Create your local `.env` file:

```powershell
Copy-Item .env.example .env
```

Set the RAWG API key in `.env`:

```text
RAWG_BASE_URL=https://api.rawg.io/api
RAWG_API_KEY=your-rawg-api-key
```

Start the Flask app:

```powershell
python run.py
```

Open this URL in your browser:

```text
http://localhost:8000/health
```

You should see:

```json
{"status":"ok"}
```

## How To Run Tests

The route tests are in `tests/test_routes.py`. They use Flask's test client and an in-memory SQLite database, so they do not change your local `stellar_api.db` file.

Run all tests from PowerShell:

```powershell
cd C:\Users\rjbin\OneDrive\Python\stellar-api
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

You should see an ending similar to:

```text
Ran 16 tests in ...
OK
```

The exact test count may increase as new routes are added.

## Basic Deployment

These are the basic steps for deploying the API on a server or cloud host.

1. Copy or clone this project onto the server.

2. Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

On Linux/macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

3. Install the required packages:

```bash
pip install -r requirements.txt
```

4. Create a production `.env` file:

```bash
cp .env.example .env
```

Update these values before going live:

- `SECRET_KEY`
- `JWT_SECRET_KEY`
- `DATABASE_URL`
- `CORS_ORIGINS`
- `RAWG_API_KEY`
- `AUTH_COOKIE_SAMESITE`
- `AUTH_COOKIE_SECURE`

Use strong, private secret values and set `CORS_ORIGINS` to your frontend domain.

For a frontend and API deployed on different Vercel domains, set:

- `CORS_ORIGINS=https://game-hub-eta-opal.vercel.app`
- `AUTH_COOKIE_SAMESITE=None`
- `AUTH_COOKIE_SECURE=true`

If `DATABASE_URL` is not set, local development uses `sqlite:///stellar_api.db`. On Vercel, the app falls back to `sqlite:////tmp/stellar_api.db` so SQLite can open a writable file during execution. Note that `/tmp` on serverless platforms is ephemeral, so SQLite data there is not durable between deployments or cold starts.

5. Run the app with Gunicorn:

```bash
gunicorn "run:app" --bind 0.0.0.0:8000
```

6. Put a reverse proxy, such as Nginx or your hosting provider's routing layer, in front of Gunicorn for HTTPS and public traffic.

7. Confirm the deployment is working:

```text
https://your-domain.com/health
```

The response should be:

```json
{"status":"ok"}
```

## Main API Endpoints

- `GET /health`
- `POST /users/register`
- `POST /users/login`
- `GET /users/me`
- `POST /users/echo`
- `POST /auth/refresh`
- `POST /auth/logout`
- `POST /rawg/game-refresh`
- `POST /rawg/genre-refresh`
- `POST /rawg/game_details/{id}`
- `GET /rawg/games`
- `GET /rawg/genres`

For protected routes, send the access token like this:

```text
Authorization: Bearer your-access-token
```

## RAWG Game Refresh

`POST /rawg/game-refresh` calls RAWG's `/games` endpoint using `RAWG_BASE_URL` and `RAWG_API_KEY` from `.env`, following pagination until it collects 300 records by default.

`POST /rawg/genre-refresh` calls RAWG's `/genres` endpoint and stores an offline snapshot in `rawg_genres`.

Every successful call clears and reloads the RAWG snapshot tables in the same SQLite database configured by `DATABASE_URL`, usually `stellar_api.db`:

- `rawg_games`
- `rawg_game_child_items`
- `rawg_genres`
- `rawg_game_details`

Nested RAWG arrays such as `platforms`, `genres`, `stores`, `tags`, `ratings`, `parent_platforms`, and `short_screenshots` are stored in `rawg_game_child_items`.

`GET /rawg/games` is your own local API. It reads the stored `raw_json` values from `rawg_games` and returns them as JSON without calling RAWG.

`GET /rawg/genres` does the same for the stored `rawg_genres` snapshot.

`POST /rawg/game_details/{id}` is a cached detail endpoint. It checks `rawg_game_details` first. If the RAWG game id is not stored yet, it calls RAWG `/games/{id}`, saves the fields `id`, `slug`, `name`, `name_original`, `description`, and the full `raw_json`, then returns that RAWG response. If the id already exists in the table, it returns the stored `raw_json` without calling RAWG.
