# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Testing policy

**Do not write tests of any kind in this repository** — no unit tests, no integration tests, no end-to-end tests, no snapshot tests, no fixtures for test harnesses. Even if a `test:*` script exists in `package.json` or `pytest` appears in tooling, treat test authoring as out of scope unless the user explicitly asks for it. Also do not add a `tests/` directory, test configuration, or testing dependencies.

## Commands

All developer commands are centralized in the root `package.json` and are invoked with `npm run <script>` from the repository root. Component is appended as a suffix (`:backend`, future: `:frontend`, etc.). Prefer these over running `uv`/`fastapi` directly, so the convention stays consistent.

- `npm run sync:backend` — install/sync backend dependencies via `uv sync`
- `npm run dev:backend` — run FastAPI in dev mode (reload) at `backend/src/api/main.py`
- `npm run prod:backend` — run FastAPI in production mode
- `npm run lint:backend` — `ruff check src`
- `npm run format:backend` — `ruff format src`

The backend requires **Python 3.14** (see `backend/.python-version`) and is managed by `uv` (lockfile: `backend/uv.lock`).

## Architecture

The backend is a FastAPI service organized in a layered style, with the package root at `backend/src/api/` (imports are of the form `api.app.<...>`, not relative). The intended request flow is:

```
HTTP request → router (api/router.py)
             → route handler (api/routes/*.py)
             → service (services/*.py)   ← business logic lives here
             → (future) extractor engine
```

Key seams to preserve when extending:

- **`main.py` is the composition root.** It wires global exception handlers that wrap every error — `AppException`, `RequestValidationError`, `StarletteHTTPException`, and the catch-all `Exception` — into a uniform JSON envelope: `{ "error": { "code", "message", ... } }`. New error paths should raise a subclass of `AppException` (from `core/exceptions.py`) rather than returning ad-hoc error dicts, so clients see a stable shape.
- **Routing is two-tiered.** `api/router.py` is the aggregator; it mounts each feature's `APIRouter` under its own prefix and tag. New feature routes go in `api/routes/<feature>.py` and get included in `router.py`. The whole aggregator is mounted under `settings.API_V1_PREFIX` (`/api/v1`) in `main.py` — never hardcode `/api/v1` in route modules.
- **Services encapsulate logic; routes stay thin.** Route handlers should resolve a service via `Depends(...)` from `app/dependencies/__init__.py` and delegate. The service constructor takes its collaborators (currently just `Settings`) by injection — do not call `get_settings()` inside a service.
- **Dependencies module is the DI wiring layer.** When a new service is added, add a `get_<service>` factory to `app/dependencies/__init__.py` so route handlers never construct services directly.
- **Settings are a single cached `Settings` object** (`core/config.py`) built from env/`.env` via `pydantic-settings`, exposed through `@lru_cache`'d `get_settings()`. Always inject it via `Depends(get_settings)` rather than importing the instance.
- **Schemas (Pydantic models) live in `app/schemas/` and are the only type that crosses the HTTP boundary.** Use `HttpUrl` (not `str`) for URL inputs so validation happens before the handler runs.

## Project intent (why this exists)

This is a social-media media-downloader backend (e.g. given a URL from Instagram/TikTok/etc., resolve it and return downloadable media). Platform extractors are expected to be the most volatile part of the system; the architecture above (thin routes, injected services, uniform error envelope) is set up so that a **multi-strategy extraction engine** can be added as a service layer without touching routes or error handling. When adding extractor code, keep each platform's logic isolated in its own module and expose it to the API through a single service interface — do not leak platform-specific types into routes or schemas.
