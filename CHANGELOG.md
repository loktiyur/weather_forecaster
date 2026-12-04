# Changelog

All notable changes to this project. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [1.9.1](https://github.com/loktiyur/weather_forecaster/compare/v1.9.0...v1.9.1) (2026-12-04)


### Features

* Added statistics API[phase 10.2] ([#33](https://github.com/loktiyur/weather_forecaster/issues/33)) ([f9526b8](https://github.com/loktiyur/weather_forecaster/commit/f9526b8b390edfea06fa05e0f7c2efb148d500d0))

## [1.9.0](https://github.com/loktiyur/weather_forecaster/compare/v1.8.0...v1.9.0) (2026-12-04)


### Features

* Added stats recording[phase 10.1] ([#31](https://github.com/loktiyur/weather_forecaster/issues/31)) ([2e4e941](https://github.com/loktiyur/weather_forecaster/commit/2e4e941ee6d1af1b357e3382fc518959ed21912b))

## [1.8.0](https://github.com/loktiyur/weather_forecaster/compare/v1.7.0...v1.8.0) (2026-11-30)


### Features

* Added authentication frontend[phase 9.3] ([#29](https://github.com/loktiyur/weather_forecaster/issues/29)) ([a7869f8](https://github.com/loktiyur/weather_forecaster/commit/a7869f8bf58b278c8c07fe904d740db5b0795f16))

## [1.7.0](https://github.com/loktiyur/weather_forecaster/compare/v1.6.1...v1.7.0) (2026-11-27)


### Features

* Added prefernces backend[phase 9.2] ([#27](https://github.com/loktiyur/weather_forecaster/issues/27)) ([d0aa895](https://github.com/loktiyur/weather_forecaster/commit/d0aa8951bb628495defe673d6a9c7d5c2ad8dff7))

## [1.6.1](https://github.com/loktiyur/weather_forecaster/compare/v1.6.0...v1.6.1) (2026-11-23)


### Bug Fixes

* Fixed release smoke test[phase 9.1] ([#25](https://github.com/loktiyur/weather_forecaster/issues/25)) ([00f66fa](https://github.com/loktiyur/weather_forecaster/commit/00f66fac6073742c2c65d00ddc8d8496c12e7596))

## [1.6.0](https://github.com/loktiyur/weather_forecaster/compare/v1.5.0...v1.6.0) (2026-11-23)


### Features

* Added backend authentication[phase 9.1] ([#23](https://github.com/loktiyur/weather_forecaster/issues/23)) ([56a2555](https://github.com/loktiyur/weather_forecaster/commit/56a2555f95c70fd6bf7ca4078199bfa68321f221))

## [1.5.0](https://github.com/loktiyur/weather_forecaster/compare/v1.4.0...v1.5.0) (2026-11-20)


### Features

* Added places table[Phase 8.4] ([#21](https://github.com/loktiyur/weather_forecaster/issues/21)) ([8baa58e](https://github.com/loktiyur/weather_forecaster/commit/8baa58e061068e9cd0263be6ab7cc5352113f07f))

## [1.4.0](https://github.com/loktiyur/weather_forecaster/compare/v1.3.0...v1.4.0) (2026-11-04)


### Features

* SQLAlchemy session added [Phase 8.2] ([#18](https://github.com/loktiyur/weather_forecaster/issues/18)) ([bf4321b](https://github.com/loktiyur/weather_forecaster/commit/bf4321bd9981f3cc919f34684e7364ad1807c11f))

## [1.3.0](https://github.com/loktiyur/weather_forecaster/compare/v1.2.0...v1.3.0) (2026-10-27)


### Features

* Created postgres docker container[Phase 8.1] ([#16](https://github.com/loktiyur/weather_forecaster/issues/16)) ([c4956ce](https://github.com/loktiyur/weather_forecaster/commit/c4956ceb158509db3135b1185f90915d0df793b0))

## [1.2.0](https://github.com/loktiyur/weather_forecaster/compare/v1.1.1...v1.2.0) (2026-10-26)


### Features

* Changed the backend project structure[Phase 7] ([#14](https://github.com/loktiyur/weather_forecaster/issues/14)) ([f98f197](https://github.com/loktiyur/weather_forecaster/commit/f98f197b4d23595ac649cf39997fba6b1fdaa17a))

## [1.1.1](https://github.com/loktiyur/weather_forecaster/compare/v1.1.0...v1.1.1) (2026-10-21)


### Bug Fixes

* Fixed pipeline bugs[TRIVIAL] ([#11](https://github.com/loktiyur/weather_forecaster/issues/11)) ([37366ba](https://github.com/loktiyur/weather_forecaster/commit/37366baebef5d7f8938eeabd35b62f4552099183))

## [1.1.0](https://github.com/loktiyur/weather_forecaster/compare/v1.0.0...v1.1.0) (2026-10-21)


### Features

* edit continue-on-error option[TRIVIAL] ([#10](https://github.com/loktiyur/weather_forecaster/issues/10)) ([8b071e3](https://github.com/loktiyur/weather_forecaster/commit/8b071e303edb09c88c04b80fe2053455c08413cd))
* edit continue-on-error option[TRIVIAL] ([#8](https://github.com/loktiyur/weather_forecaster/issues/8)) ([1bde9fc](https://github.com/loktiyur/weather_forecaster/commit/1bde9fc5c1b347c5418a5e73757307f04ee33c51))

## [1.0.0] - 2026-10-20

The basic weather app: a REST API and a web frontend, packaged as two Docker images.

### Added

**Web app**
- Search a city and see the current weather and a 7-day forecast; the search is part of the
  URL, so it can be bookmarked and shared.
- "Not the place you meant?" opens a list of every place matching the name (Odessa, Texas
  instead of Odesa, Ukraine); each entry opens exactly that place.
- Interface in English, Ukrainian, Czech and Russian, chosen in the header and remembered;
  place names, weather descriptions, units and dates follow the language. A city can be typed
  in Latin or Cyrillic whatever the interface language.
- °C / °F toggle, light and dark colour scheme, layout from phone width to desktop.
- A clear message for every error, with "Try again" for temporary problems.

**REST API** (`/api/v1`, documented at `/docs`)
- `GET /weather/current` and `GET /weather/forecast` by `city` (+ `country`, `region`) or by
  place `id`, in `lang` = `en` / `uk` / `cs` / `ru`, in metric or imperial units.
- `GET /locations/search`: populated places matching a name, with stable GeoNames ids.
- `GET /health` (liveness) and `GET /health/ready` (readiness, checks Redis).
- One error format for every error, with a code per situation (`CITY_NOT_FOUND`,
  `NOT_A_CITY`, `UPSTREAM_TIMEOUT`, ...). Names without letters (postal codes) and country
  names are rejected with an explanation instead of returning a random place.
- Redis cache (cache-aside) for places and weather, with `Cache-Control` headers; the API keeps
  working without Redis.
- Temporary failures of Open-Meteo (timeouts, 5xx, 429) are retried with backoff (tenacity).
- Structured logs (structlog): readable lines locally, JSON in the container; events with named
  fields (`request`, `upstream_retry`, `cache_unavailable`, ...); every line of a request carries
  its `X-Request-ID`, which nginx sets and the API returns. Successful health
  checks are not logged.
- Geocoding through Open-Meteo by default; GeoNames (geopy) as an alternative provider.

**Delivery**
- Docker images for the API (Python, non-root) and the web app (nginx, non-root);
  `docker compose --profile full up` runs the whole app.
- CI on every pull request: lint, format, types (mypy strict, vue-tsc), unit, API, Redis
  integration and frontend tests, a coverage gate, a check that the frontend's API types match
  the backend, and a smoke test of both images. Pull requests run only the jobs for the parts
  they change; one `CI result` check guards merging.
- Releases from Conventional Commits (release-please): `fix:` → patch, `feat:` → minor,
  `feat!:` → major, through a release PR; its tag publishes both images to GitHub Container
  Registry after a smoke test. A `PR title` check keeps titles in that format.

[1.0.0]: https://github.com/loktiyur/weather_forecaster/releases/tag/v1.0.0
