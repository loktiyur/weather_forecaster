# Roadmap

Implementation phases for the Weather Forecaster. Architecture and stack: [ARCHITECTURE.md](ARCHITECTURE.md).

The project ships in two releases:

- **Release 1.0: basic weather app.** The weather backend (done in Phases 0–3), packaged in Docker, plus a web frontend. No database: nothing in the basic app needs permanent storage.
- **Release 2.0: weather, trips and statistics.** The backend is restructured into `core` + three services (weather, trips, stats), PostgreSQL is added, and users can log in, plan trips, save places and see their statistics. Each phase includes its frontend page, so every feature is usable when it is merged.

**Workflow:** each phase is developed on its own branch (`phase-N-short-name`) and merged into `main` through a pull request. `main` is protected by a ruleset: a PR can only be merged when all required CI checks are green. Each phase also extends the pipeline when it adds something new to check.

Status legend: `[ ]` to do · `[x]` done

---

# Release 1.0: basic weather app

## Phase 0 — Project setup + CI pipeline
Branch: `phase-0-setup-ci`

- [x] Poetry project (`pyproject.toml`) with `main` and `dev` dependency groups, Python 3.12
- [x] `app/` package skeleton (other packages are added by the phase that needs them)
- [x] `.gitignore`, `.env.example`, short `README.md`
- [x] ruff (lint + format) and mypy (strict) config in `pyproject.toml`
- [x] pre-commit hooks (ruff, ruff-format, mypy, end-of-file/trailing-whitespace)
- [x] Minimal FastAPI app with `GET /health` + one smoke test (pytest fails with "no tests collected" otherwise)
- [x] `.github/workflows/ci.yml`: install Poetry with cache → `ruff check` → `ruff format --check` → `mypy` → `pytest`
- [x] Ruleset on `main`: require a PR and the CI checks to pass *(manual, in GitHub repo settings)*

**CI after this phase:** lint · format · type-check · tests

---

## Phase 1 — External API clients (refactor of `modules/connector.py`)
Branch: `phase-1-clients`

- [x] `config.py` with `pydantic-settings` (replace module-level `os.environ[...]`)
- [x] Domain exceptions: `CityNotFoundError`, `UpstreamServiceError`, `UpstreamTimeoutError`
- [x] Pydantic models: `Location`, `CurrentWeather`, `DailyForecastDay`
- [x] `GeocodingClient` abstract base class + Open-Meteo geocoding implementation
- [x] GeoNames implementation from the existing `geopy` code (selected with `GEOCODING_PROVIDER=geonames`)
- [x] Open-Meteo weather client: `current=` and `daily=` params, returns models (no pandas)
- [x] WMO weather code → description mapping
- [x] Unit tests with `respx` + JSON fixtures: success, not found, 5xx, timeout
- [x] Evolve `modules/connector.py` into `app/clients/` (use `git mv` to keep its history; the prototype's flow, params and `to_thread` handling carry over)

**CI additions:** `pytest-cov` with coverage report; fail under 80 % (`pytest --cov` in CI; plain `pytest` skips coverage so single files can be run)

---

## Phase 2 — REST API layer
Branch: `phase-2-api`

- [x] `create_app()` + lifespan managing a shared `httpx.AsyncClient`
- [x] `WeatherService` (geocode → fetch), injected via `Depends`; depends on `GeocodingClient` / `WeatherClient` interfaces
- [x] `GET /api/v1/weather/current`, `GET /api/v1/weather/forecast`, `GET /api/v1/locations/search`
- [x] Query validation with Pydantic query models (`city` length + whitespace trimming, `country` ISO code, `days` 1–16, `units` enum)
- [x] Exception handlers → unified error JSON (404 / 405 / 422 / 502 / 504), upstream details logged, not leaked
- [x] API tests via `httpx.AsyncClient` + `ASGITransport` and `dependency_overrides`
- [x] Check Swagger at `/docs` looks clean (descriptions, examples, documented error responses)
- [x] `Cache-Control` response headers *(moved to Phase 3, together with the Redis TTLs)*

**CI additions:** none required (coverage gate now covers the API)

---

## Phase 3 — Redis cache
Branch: `phase-3-redis`

Redis runs in Docker. Tests use a **real** Redis, not fakeredis: locally the `redis-test` container, in CI a GitHub Actions service container.

**Infrastructure**
- [x] `docker-compose.yml`: `redis` (dev, port 6379, persistent volume) and `redis-test` (port 6380, no persistence), both `redis:7.4-alpine` with healthchecks. The app itself keeps running on the host with `uvicorn --reload`
- [x] `REDIS_URL` setting; `redis.asyncio` client created in the lifespan and closed on shutdown

**Caching**
- [x] `Cache` interface (Protocol) + `RedisCache` implementation (string values, TTL per key; the service serialises models to JSON with Pydantic), key layout in `app/cache/keys.py`
- [x] Cache-aside in `WeatherService` with the keys/TTLs from ARCHITECTURE.md §8: geocoding 7 days, current weather 10 min, forecast 1 h
- [x] `cached: true/false` in weather responses
- [x] Graceful degradation: if Redis is down, log a warning and call the upstream API as if there were no cache
- [x] `Cache-Control: public, max-age=<TTL>` response headers matching the TTLs (REST "cacheable" constraint)
- [x] `GET /health/ready` checks Redis (`503` if unreachable)

**Tests**
- [x] `integration` pytest marker for tests that need real infrastructure
- [x] `RedisCache` integration tests against real Redis: get/set, JSON round-trip, TTL expiry, Redis down (client pointed at a closed port)
- [x] `WeatherService` unit tests with a small in-memory `Cache` test double (a double of *our own* interface, not an imitation of Redis): hit skips the HTTP call, miss stores the result, cache errors are ignored
- [x] Integration tests fail with a hint (`docker compose up -d redis-test`) when the test Redis is not reachable, locally and in CI; they are never skipped
- [x] poe tasks: `test-unit` (`-m "not integration"`), `test-integration` (`-m integration`); `test-cov` runs everything with the coverage gate

**CI additions:** the pipeline is split into two jobs, and both are required checks in the `main` ruleset:
- `checks` (check name `Lint, type-check, test`, unchanged so the existing ruleset keeps working): lint · format check · type check · unit + API tests (no Docker)
- `Redis integration`: `redis:7.4-alpine` service container · integration tests · coverage gate over the whole suite

---

## Phase 4 — Container images + full stack
Branch: `phase-4-docker`

Development keeps running the app on the host (`uvicorn --reload`). The image is what gets deployed and what CI checks.

- [x] Multi-stage `Dockerfile` for the API: Poetry installs into a virtualenv in a build stage → slim Python runtime stage, non-root user, `HEALTHCHECK` on `/health`
- [x] `.dockerignore` as an allow-list: only `app/`, `pyproject.toml` and `poetry.lock` reach the build (no tests, caches, `.git`, `.env`, `frontend/`)
- [x] `api` service in `docker-compose.yml` under the `full` profile, with `REDIS_URL=redis://redis:6379/0` and `depends_on: redis (healthy)`
- [x] `docker compose --profile full up` starts the whole basic app (api + redis); `docker compose up` still starts only the infrastructure
- [x] Image runs Uvicorn without `--reload`, settings only from environment variables
- [x] Host port configurable (`API_PORT`, default 8000)
- [x] `scripts/smoke_test.sh` + `poe smoke-test`: readiness, OpenAPI, a real weather request, the cache hit, the error format
- [x] README: development mode vs full stack

**CI additions:** new job `Docker image`: build the image (layer cache between runs) · start the `full` profile and wait for healthchecks · `scripts/smoke_test.sh` · container logs on failure · shut down. Required check in the ruleset.

---

## Phase 5 — Frontend (basic UI)
Branch: `phase-5-frontend`

A Vue 3 + TypeScript single-page app in `frontend/`, using only the public REST API (ARCHITECTURE.md §9).

**Setup**
- [x] `frontend/` with Vite, Vue 3, TypeScript (strict), Vue Router, ESLint + Prettier, Vitest + Vue Test Utils
- [x] API types generated from the backend's OpenAPI schema with `openapi-typescript` (`scripts/export_openapi.py` → `frontend/openapi.json` → `src/api/schema.d.ts`, `poe generate-api`); typed calls with `openapi-fetch`, every failure becomes an `ApiError` with the backend's error code
- [x] Dev server proxies `/api` to `localhost:8000` (no CORS setup needed)

**Pages and components**
- [x] Search page: city input → current weather card + 7-day forecast list; current weather, forecast and alternatives load in parallel, and a slow answer to an older search can never overwrite a newer one
- [x] The search lives in the URL (`/?city=Prague&country=CZ`): bookmarkable, shareable, back button works
- [x] Ambiguous names: "Not the place you meant? See N other places matching …" links to a places page (`/places?q=Odessa`) listing up to 20 matches from `/locations/search`; each entry opens exactly that place
- [x] Weather endpoints accept an optional `region` (`city=Odessa&country=US&region=Missouri`), so same-name places inside one country can be selected. With a region the name must match exactly, because the geocoder also returns fuzzy matches ("Saint Paris" for "Paris")
- [x] Location ids: `location.id` is the GeoNames id (stable, the same in every language); the weather endpoints accept `id`, and the places list links by id, so a link survives a language switch and even two places with the same name in the same region (Paris, Ohio, twice) are told apart
- [x] Postal codes and numbers are not looked up: the geocoder would match them as postcodes (`10001` → New York, `123` → a random postcode prefix). `city` / `q` must contain a letter (API: `422 VALIDATION_ERROR`; the form explains it before sending)
- [x] Only populated places: the geocoder also returns countries, dams, parks, airports. A country name ("Germany") answers `404 NOT_A_CITY` instead of the weather at the country's centre point or a town that only shares an old name (Germany → Camp Dennison, Ohio); the page explains it and links to the towns really called Germany. Providers implement one method, `GeocodingClient.find()`
- [x] Units toggle (metric / imperial), remembered in `localStorage`

**Languages:** English, Ukrainian, Czech, Russian
- [x] `vue-i18n`: messages in `src/i18n/locales/{en,uk,cs,ru}.json`, typed from `en.json` (a missing key fails `vue-tsc`), plural rules per language, dates through `Intl`; `<html lang>` follows the choice
- [x] Language picker in the header (each language in its own name); remembered in `localStorage`, the browser's language is the first default; switching reloads the page data in the new language
- [x] API parameter `lang` (`en` / `uk` / `cs` / `ru`) on the weather and search endpoints: place names, weather descriptions and unit labels in that language; place cache entries per language, weather entries shared by all languages
- [x] Names in any alphabet: without an exact match the name is retried in the other languages of the same alphabet, and places found that way are fetched by id in the interface language (`Київ` with an English interface → Kyiv, Ukraine; `Germany` with a Russian interface → `NOT_A_CITY`)
- [x] GeoNames provider (geopy) keeps its limits: names in English, lookup by `id` answers `501 NOT_SUPPORTED`
- [x] Loading, empty and error states mapped from the API error codes (`CITY_NOT_FOUND`, `NOT_A_CITY`, `UPSTREAM_TIMEOUT`, …)
- [x] Responsive layout (phone width up to desktop), light and dark colour scheme
- [x] Open-Meteo attribution in the footer (required by its CC BY 4.0 licence)

**Packaging**
- [x] Multi-stage `frontend/Dockerfile`: Node builds the static files → unprivileged nginx (non-root) serves them and proxies `/api`, `/health`, `/docs` to the `api` service; hashed assets cached for a year, `index.html` never cached, security headers
- [x] `web` service in the `full` profile: `docker compose --profile full up` → open http://localhost:8080

**Tests**
- [x] Vitest tests: API client (query building, error mapping, network failure), formatting, units storage, place links, i18n (same keys in every language, plural forms, language detection), and both pages through the real router with a mocked API module (search, URL, places list, ids, error messages, retry, units, languages, cached badge, stale responses)

**CI additions:** new job `Frontend`: **generated API types are up to date** (regenerate from the backend code and fail on a diff) · ESLint · Prettier · `vue-tsc` · Vitest · build. The `Docker image` job also builds the `web` image and the smoke test checks http://localhost:8080 (page, deep links, `/api` proxy). Required check in the ruleset.

---

## Phase 6 — Release 1.0
Branch: `phase-6-release`

- [x] Retries with `tenacity` in `get_json` for temporary upstream failures (timeouts, dropped connections, 5xx, 429): 3 attempts, exponential backoff with jitter, 8 s budget; other 4xx are never retried; each retry is logged
- [x] Structured logging with `structlog` (JSON in containers, readable locally), also for uvicorn's and httpx's log lines; our own code logs in one style, an event name plus fields (`upstream_retry`, `cache_unavailable`, ...); request id middleware: `X-Request-ID` in responses and on every log line of the request, created by nginx and written into its access log too
- [x] `LOG_LEVEL` and `LOG_FORMAT` settings
- [x] Successful health checks (`/health`, `/health/ready`) kept out of the access log; failing ones are logged
- [x] README: screenshots, quick start (`docker compose --profile full up`), API examples, logs, releases, links to the docs
- [x] `CHANGELOG.md`; versions set to 1.0.0 (`pyproject.toml`, the API, `frontend/package.json`; a test keeps the API and `pyproject.toml` in step)
- [ ] First release `v1.0.0` by hand after this phase is merged (README → Releases → First release); later releases come from release PRs

**CI additions:**
- [x] **Pull requests run only the jobs for the parts they change.** A first job, `Changes` (`dorny/paths-filter`), compares the PR branch with `main` and decides per job; the other jobs start only when their files changed:

  | Job | Runs when the PR changes |
  |-----|--------------------------|
  | `Lint, type-check, test` | `app/`, `tests/`, `scripts/`, `pyproject.toml`, `poetry.lock`, `*.md` (ruff also checks the Python examples in Markdown) |
  | `Redis integration` | `app/`, `tests/`, `pyproject.toml`, `poetry.lock` |
  | `Docker image` | `app/`, `frontend/`, `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `scripts/smoke_test.sh`, `pyproject.toml`, `poetry.lock` |
  | `Frontend` | `frontend/`, `app/` (a backend change can change the API contract this job checks), `scripts/export_openapi.py` |

  A change to `.github/workflows/` runs every job.
- [x] **Pushes to `main` (every merge) always run all jobs**, whatever changed.
- [x] **One required check, `CI result`.** It waits for all jobs and fails if any of them failed; skipped jobs count as passed. The ruleset then requires only this check, so a PR that skips jobs is not blocked by checks that never reported, and a new job needs no ruleset change.
- [x] On tag `v*.*.*` (`publish.yml`): check the tag against the versions in the code, build both images, smoke-test them, then push them to GitHub Container Registry (`<version>`, `<major>.<minor>`, `latest`); first CD step
- [x] Versions from Conventional Commits with **release-please**: `fix:` → patch, `feat:` → minor, `feat!:` / `BREAKING CHANGE:` → major, `Release-As:` for milestones, `chore:` & co. release nothing. Every merge updates one release PR (versions in all five files + `CHANGELOG.md`), which merges itself once its checks pass; that creates the tag, which publishes the images. From minor 50 on the release PR waits for a manual merge, with a comment suggesting to decide about a milestone release
- [x] `PR title` check (`amannn/action-semantic-pull-request`): with squash merging the title is the commit release-please reads
- [x] `scripts/export_openapi.py` writes whole-number floats like JavaScript (`16`, not `16.0`), so release-please's rewrite of `openapi.json` keeps the "API types up to date" check green

---

# Release 2.0: weather, trips and statistics

## Phase 7 — Restructure into core + services
Branch: `phase-7-restructure`

The code moves into the structure from ARCHITECTURE.md §6. **No behaviour change**: the existing tests prove the move is safe, and the API contract (OpenAPI schema) stays identical.

- [x] `app/core/`: config, HTTP client + `get_json`, errors, shared exceptions
- [x] `app/core/cache/`: `Cache` interface, `RedisCache` (the only module importing `redis`), and `get_or_load()`, the cache-aside logic moved out of `WeatherService` (a cache failure counts as a miss)
- [x] `app/services/weather/`: router, service, schemas, `cache_keys.py` (key formats and TTLs: weather decisions, not core's), `providers/` (renamed from `clients/`: Open-Meteo, GeoNames)
- [x] `/health` and `/health/ready` in `app/core/health.py`: readiness asks the cache directly instead of going through `WeatherService`
- [x] Tests mirror the new layout in the top-level `tests/` (ARCHITECTURE §11, §13): `tests/core/...` and `tests/services/<service>/{unit,api,integration}/`; shared `conftest.py`, `doubles.py`, `logs.py` and `fixtures/` stay at the top. Tests are not moved into `app/`: they would ship in the image and fall under the import rules
- [x] Dependency rules written down as import-linter contracts in `pyproject.toml` (no imports from core into services or `main`; `redis` imported only in `core/cache/redis.py`); `poe architecture`. The contracts for trips and stats come with those services

- [x] Frontend grouped by feature (ARCHITECTURE.md §9.1): `src/shared/` (API client, i18n, common components) and `src/features/weather/`; `main.ts`, `App.vue` and `router.ts` stay at the top as the app shell; tests in `frontend/tests/<feature>/`. Folders for `auth`, `trips` and `stats` come with their phases
- [x] Frontend import rules with ESLint's `no-restricted-imports`: features use `shared`, `shared` imports no feature, features import each other only where allowed (`ALLOWED_FEATURE_IMPORTS`: `trips` → `weather`, `weather` → `stats` are added with those features); `../` imports across folders are errors

**CI additions:** new step `Architecture` (`lint-imports`) in the `Lint, type-check, test` job; the frontend import rules run in the `Frontend` job's existing lint step. The `Frontend` job's "API types up to date" check proves the contract did not change.

---

## Phase 8 — PostgreSQL foundation

Four pull requests, each small enough to review on its own and each leaving `main` working. Every PR brings the tests for its own code. Indexes are added in the phase whose queries need them (Phase 10: time windows of `search_events`; Phase 11: `trips(user_id)` and the stop constraints), so each one has a query to justify it.

### 8.1 — Postgres containers
Branch: `phase-8.1-postgres-containers` · PR title `build: …` (no release)

- [x] `db` (dev, port 5432, persistent volume) and `db-test` (port 5433, tmpfs) as `postgres:16-alpine` with healthchecks in `docker-compose.yml`; `api` in the `full` profile depends on `db`
- [x] Setting `DATABASE_URL` (the API container gets `…@db:5432/weather_app`); `.env.example` and README updated. `TEST_DATABASE_URL` is read by the test fixture in 8.2, like `TEST_REDIS_URL`
- [x] No Python code uses the database yet

### 8.2 — SQLAlchemy async session
Branch: `phase-8.2-db-session` · PR title `feat: …` (the readiness answer gains `postgres`: minor release)

- [x] `app/core/db.py`: SQLAlchemy 2.0 async engine (`asyncpg`), session dependency, `Base`; the engine is created in the lifespan and disposed on shutdown
- [x] `GET /health/ready` also checks Postgres
- [x] Integration tests against `db-test`: a fixture that fails (never skips) when the container is not running, like Redis; tests for the session and readiness; markers `redis` and `postgres` under `integration`

**CI additions:** new job `Postgres integration`: `postgres:16-alpine` service container · Postgres integration tests. Until 8.3 merges the coverage, the gate in `Redis integration` runs without the Postgres tests

### 8.3 — Alembic
Branch: `phase-8.3-alembic` · PR title `build: …` (no release)

- [x] Alembic with async support; one schema per service (ARCHITECTURE.md §8); the first migration creates schema `weather` (still empty)
- [x] Migrations run on container start in the `full` profile: a one-off `migrate` container (the API image running `alembic upgrade head`) that `api` waits for
- [x] Migration test on `db-test`: upgrade to head and downgrade to base; also one head only and `alembic check` as a test

**CI additions:**
- `Postgres integration` also runs `alembic upgrade head` and `alembic check` (models and migrations in sync)
- coverage is combined: each test job uploads its coverage data, a `Coverage` job merges it and applies the 80 % gate (two integration jobs now: Redis and Postgres)

### 8.4 — Places table
Branch: `phase-8.4-locations-table` · PR title `feat: …` (minor release)

- [x] `weather.locations`: places stored once, keyed by the GeoNames id the API already returns as `location.id` (Phase 5), upserted from geocoding results (`INSERT … ON CONFLICT`); primary key on the id. No separate `provider_id`: both providers return GeoNames ids, so the id already is the provider's id
- [x] `weather.location_names`: the names (place, country, region) per place and language, primary key `(location_id, language)`, `ON DELETE CASCADE`; one name column could serve only one of the four languages
- [x] `CHECK` constraints on coordinates and language
- [x] `GET /api/v1/locations/{id}?lang=`; lookups by id are served from the table before asking the provider (after the Redis cache); places from geocoding by name and from searches are stored too
- [x] The table is optional like the cache: if Postgres is down, the provider answers and `location_store_unavailable` is logged
- [x] Integration tests for the repository (upsert, names per language, lookup by id, constraints) and for the request path through the real database
- [x] Alembic connects with `search_path=public`: the database user is called `weather` like the schema, so `"$user"` made `weather` the default schema, which `alembic check` leaves out

---

## Phase 9 — Authentication

Three pull requests: two for the backend, one for the frontend, so security-sensitive backend code and UI code are reviewed separately. **An exception to "each phase includes its frontend page":** after 9.1 and 9.2, login and preferences can be used through the API (Swagger at `/docs`, `curl`); the app gets its pages in 9.3. Each backend PR still regenerates the frontend's API types (`poe generate-api`), because the `Frontend` job's "API types up to date" check fails otherwise.

### 9.1 — Auth backend
Branch: `phase-9.1-auth-backend` · PR title `feat: …` (minor release)

- [x] `app/core/auth/`: schema `auth`, table `users` (email unique and stored lower-case, password hash, `preferences JSONB`, `created_at`); its migration
- [x] Password hashing with Argon2 (`pwdlib`); a login with an unknown email checks a dummy hash, so the response time does not reveal who has an account
- [x] `POST /api/v1/auth/register` (logs in too), `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/me`; errors in the shared format (`401 UNAUTHORIZED`, `409 CONFLICT`)
- [x] JWT (`PyJWT`) in an **httpOnly, Secure, SameSite=Lax cookie**, not readable by page scripts; settings `JWT_SECRET`, `JWT_TTL_MINUTES`, `COOKIE_SECURE`; the API refuses the development secret with `APP_ENV=prod`
- [x] `current_user` / `optional_user` dependencies for the services (`CurrentUser`, `OptionalUser`)
- [x] Tests: hashing and tokens (expired, tampered, wrong algorithm); the endpoints against the real test Postgres: cookie flags, duplicate emails, failed logins, protected routes return `401`
- [x] `.gitattributes` marks the generated API types, so GitHub collapses them in reviews

**CI additions:** import-linter contract "only `core/auth/security.py` imports `jwt` and `pwdlib`"; coverage traces greenlets (SQLAlchemy's async layer)

### 9.2 — Preferences backend
Branch: `phase-9.2-preferences-backend` · PR title `feat: …` (minor release)

- [x] `PATCH /api/v1/me/preferences`: validated by a Pydantic model (units, language), stored in `auth.users.preferences`; `GET /me` returns them. Only the chosen fields are stored; `null` removes a choice; one atomic `UPDATE`, so parallel changes of different fields both survive
- [x] `Units` moved to `app/core/units.py` (next to `Language`), so `core/auth` can use it without importing the weather service
- [x] Weather endpoints use the logged-in user's units when `units` is not given; guests keep the default. The user is loaded only then (`UserLoaderDep`), and such answers carry `Cache-Control: private`
- [x] Tests: validation (`422`), partial updates keep the other preferences, `null`, parallel updates, weather units for users and guests, `public` / `private` caching

**CI additions:** none beyond new tests

### 9.3 — Auth frontend
Branch: `phase-9.3-auth-frontend` · PR title `feat: …` (minor release)

- [x] `features/auth/`: register / login / logout (one form for both), user menu in the header (an avatar with a menu: email, Account, Log out), account page (`/account`: email, member since, units and language, log out)
- [x] `GET /me` on start into a Pinia user store (`features/auth/store.ts`); `meta.requiresAuth` routes with a guard redirecting guests to `/login?next=…` (`next` only as an in-app path), `meta.guestOnly` for the login and register pages; any `401` clears the store, and on a page that needs a login redirects the same way
- [x] Preferences from `localStorage` for guests; after login the saved ones from `/me` take over (a choice the account never made is taken from the browser and saved), changes go to `PATCH /me/preferences`; units are one shared value for the whole app (a Pinia store)
- [x] Texts in all four languages; Vitest tests for the pages, the store, the guard, the `401` handling and the preference sync
- [ ] Small API changes the UI turns out to need are part of this PR

**CI additions:** none beyond new tests

---

## Phase 10 — Statistics service

Three pull requests, like Phase 9: recording, the statistics API, the frontend. After 10.1 searches are recorded (visible in the database), after 10.2 the statistics can be read through the API, and 10.3 adds the pages.

### 10.1 — Recording searches
Branch: `phase-10.1-stats-recording` · PR title `feat: …` (minor release)

- [x] `app/core/events.py`: in-process publish/subscribe, no broker. `publish` starts the handlers as background tasks and returns at once; a failing handler is only logged; at most 1000 events wait (more are dropped with a warning); on shutdown running handlers get 5 s to finish
- [x] `LocationSearched` (query as typed, location id or none if nothing matched, user id if logged in): published by `GET /weather/current` only, so a search (which also asks for the forecast) counts once. A place, a name that matches nothing, a country instead of a city and an unknown id are recorded; a provider failure is not. The user id comes from the login token, without a database query
- [x] `app/services/stats/`: schema `stats`, table `search_events`, one row per search: `query`, `location_id` (no foreign key: the id stays meaningful even if storing the place failed), `user_id` (`ON DELETE SET NULL`; a token of a deleted account is stored as a guest), `created_at`. Nothing identifies guests: no IP, no session
- [x] Retention 90 days: a cleanup in the `api` process at startup and then once a day, deleting in batches (`FOR UPDATE SKIP LOCKED`, so several instances never wait for each other); index on `created_at` for it
- [x] Statistics never break the app: a database failure is logged (`search_event_not_saved`, `search_events_cleanup_failed`) and the request is answered as usual

**CI additions:** import-linter contract "weather and stats never import each other"

### 10.2 — Statistics API
Branch: `phase-10.2-stats-api` · PR title `feat: …` (minor release)

- [x] `GET /api/v1/stats/popular?days=7&country=CZ&lang=uk&limit=10`: the most searched places of the last `days` **complete UTC days** (today not included), anonymous counts only; a place is listed after at least 3 searches. The window moves only at midnight UTC, so the answer is the same all day: cached in Redis until midnight (the date is in the key) and sent with the same `Cache-Control` expiry. No scheduled job: a flushed cache recomputes the same list
- [x] `GET /api/v1/me/stats?days=30&tz=Europe/Prague`: my top places, searches per day (in my time zone, days without searches as 0), my recent searches that found nothing; live, not cached
- [x] `days` at most 90 (the retention); names in `lang` from `weather.location_names` (a read-only join, documented as the one exception to "only your own tables")
- [x] Index `(user_id, created_at)` for my statistics; SQL with `GROUP BY`, `date_trunc`, `generate_series`, window functions (`rank()`)
- [x] Smoke test checks `/stats/popular`; `503 STATS_UNAVAILABLE` when Postgres is down

**CI additions:** none beyond new tests

### 10.3 — Statistics frontend
Branch: `phase-10.3-stats-frontend` · PR title `feat: …` (minor release)

- [ ] `features/stats/`: "Popular" chips on the search page (hidden while empty), loaded when the page opens and when the language or country changes; no polling
- [ ] Statistics page (`/stats`, login required) with a searches-per-day chart drawn as plain SVG (no chart library), top places and unresolved searches; "Statistics" in the account menu
- [ ] Privacy page (footer link) and a line on the account page: what is stored in the browser (login cookie, units and language) and on the server (searches for 90 days, guests anonymously); no cookie banner, as nothing beyond what is strictly necessary or chosen by the user is stored
- [ ] Texts in all four languages; Vitest tests

**CI additions:** none beyond new tests

---

## Phase 11 — Trip builder service
Branch: `phase-11-trips`

- [ ] `app/services/trips/`: schema `trips`, tables `trips` and `trip_stops`
- [ ] `trip_stops`: `start_date` and `end_date` required (`NOT NULL`); `stop_order` orders the stops, also those on the same day (travel day, day trip); gaps in `stop_order` are allowed (removing a stop does not renumber the others) — ARCHITECTURE.md §8.2 "Trip stops"
- [ ] Database constraints: `CHECK (end_date >= start_date)`; `UNIQUE (trip_id, stop_order) DEFERRABLE INITIALLY DEFERRED` (reordering in one transaction); stays of one trip share at most a boundary day (exclusion constraint on `daterange(start_date, end_date, '()')`, `btree_gist`); foreign keys `trip_stops.trip_id` `ON DELETE CASCADE`, `trips.user_id` `ON DELETE CASCADE`, `trip_stops.location_id` `ON DELETE RESTRICT`
- [ ] Index `trips(user_id)` for "my trips"; `UNIQUE (trip_id, stop_order)` already serves "the stops of a trip, in order"
- [ ] A trip has **at least two stops** (one place is a normal weather search, not a trip): `min_length=2` on the create request (`422`); removing a stop that would leave fewer than two → `409` with a hint to delete the trip instead
- [ ] `TripService` checks across rows after every write, in the same transaction (one query with `lag(...) OVER (ORDER BY stop_order)`): the order agrees with the dates (each stop starts on or after the day the previous one ends), and **the same place is never twice in a row** (returning to it later, e.g. a day trip or a round trip, is allowed); violations → `409`
- [ ] Create a trip with its stops in one transaction; add / move / remove stops; adding a stop locks the trip row (`SELECT … FOR UPDATE`) so two parallel adds cannot take the same `stop_order`
- [ ] Every stop endpoint checks both parts of the URL: the stop belongs to the trip, and the trip belongs to the caller
- [ ] `GET/POST/PATCH/DELETE /api/v1/me/trips…`, only the owner can see or change a trip
- [ ] `GET /api/v1/me/trips/{id}/forecast`: the weather for each stop on its own dates, fetched concurrently through `WeatherService` (and its cache)
- [ ] Stops more than 16 days ahead return "forecast available from <date>" instead of data
- [ ] Frontend (`features/trips/`): trip list, trip editor (stops, dates, order), trip forecast view

**CI additions:** none beyond new tests

---

## Phase 12 — My places + dashboard
Branch: `phase-12-places`

- [ ] In the weather service: table `weather.favourite_places` (user, location, position, nickname, `UNIQUE(user_id, location_id)`)
- [ ] `GET/POST/PATCH/DELETE /api/v1/me/places`
- [ ] `GET /api/v1/me/dashboard`: current weather for all my places, fetched concurrently (`asyncio.gather`)
- [ ] Home place: one of my places marked as home (the dashboard and the search page start with it)
- [ ] Frontend (`features/weather/`): dashboard page, "save place" button on the search page
- [ ] README and screenshots updated, `CHANGELOG.md`
- [ ] Tag `v2.0.0`

**CI additions:** none beyond new tests

---

## Optional extensions
- [ ] Deploy to GCP Cloud Run with Terraform (CI: `terraform fmt -check` + `terraform validate`)
- [ ] Rate limiting (Redis token bucket)
- [ ] Weather alerts: a scheduled worker checks user rules; events through **RabbitMQ** instead of the in-process bus
- [ ] gRPC interface alongside REST
- [ ] Prometheus metrics, OpenTelemetry tracing
- [ ] End-to-end browser tests (Playwright) against the `full` profile
