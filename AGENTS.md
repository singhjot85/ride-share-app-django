# AGENTS.md — LoadShare Project Guide

Host-specific context and rules for AI agents and developers working on LoadShare.

> **Project:** LoadShare — route-based logistics connecting heavy-vehicle drivers with parcel senders across India.
> **Status:** POC. Keep scope tight; do not build for scale not yet needed.
> **Core framework rules:** Generic Django, DRF, Celery, tenancy, testing, and template rules live in [`backend/core-common-django-apps/AGENTS.md`](backend/core-common-django-apps/AGENTS.md) and apply here by reference. This file adds only LoadShare-specific layout, overrides, and boundaries.

---

## 1. Repository Layout

```
loadshare/
├── backend/                     # Django + DRF API, Celery workers
│   ├── apps/
│   │   ├── transit/             # PostGIS routes, orders, cargo, FSMs, services, tasks
│   │   └── users/               # Swapped AUTH_USER_MODEL (is_driver, is_shipper) + permissions
│   ├── config/                  # Settings (base, local, test, production), URLs, WSGI/ASGI
│   ├── core-common-django-apps/ # Git submodule — shared core framework (READ-ONLY)
│   ├── db_migrations/           # All concrete migrations (via MIGRATION_MODULES)
│   ├── labels/                  # Bilingual (en / hi) JSON label files
│   ├── overrides/               # Host template views (LandingPageView)
│   ├── setup/                   # Host fixtures & dev seed JSON
│   ├── static/ & templates/     # Host static assets and Jinja2 templates
│   └── tests/                   # Host pytest suite
├── compose/                     # Docker Compose files (local/, production/)
├── docs/                        # Agent planning & handoff records (docs/<slug>/analysis.md, handoff.md)
├── frontend/                    # Sender web app placeholder (currently Readme only)
└── Makefile                     # Root dev commands (includes core's scripts/common.mk)
```

---

## 2. Host-Specific Hard Rules

In addition to all 17 rules in [`backend/core-common-django-apps/AGENTS.md`](backend/core-common-django-apps/AGENTS.md):

1. **Core submodule is strictly read-only:** Never edit, stash, checkout, or commit inside `backend/core-common-django-apps/` from a host session (even if asked verbally). If a root cause or needed change is in core, stop and load `core-boundary`.
2. **Swappable models & getters:** Always use `get_<model>_model()` from `apps.transit` / `apps.users` / `core.apps.<app>` and `settings.*_MODEL` for FKs. Never import concrete models directly.
3. **Host-specific Make targets:** Always run Django, Celery, and pytest commands via `make` (never raw `pytest`, `poetry run pytest`, or `docker compose exec ... pytest`). Only `poetry run pre-commit run --all-files` runs on the host.
4. **No scope creep:** Out of scope for POC: Kubernetes, Kafka, WebSockets, third-party KYC, escrow/payouts, ratings, iOS, ML/DL.

---

## 3. Tech Stack Deltas (vs Core)

| Layer | Host Addition |
|---|---|
| Database / Geo | PostgreSQL + PostGIS (`django.contrib.gis.db.backends.postgis`) |
| Maps / Routing | Leaflet / MapLibre + OpenRouteService (HGV), CartoDB admin map tiles |
| Push / SMS / Payments | FCM / MSG91 / Razorpay (test mode) |
| i18n | Bilingual English (`en`) and Hindi (`hi`) via `loadshare_lang` cookie |

---

## 4. Commands (`Makefile` + `scripts/common.mk`)

```bash
make t                          # Run all tests
make t TEST_DIR=<path>          # Run tests in one directory
make tf TEST_FILTER=<expr>      # Run filtered tests
make cov TEST_DIR=<path>        # Run tests with branch coverage report
make mm APP_LABEL=<app>         # Make migrations into backend/db_migrations/
make m                          # Apply public migrations
make ms                         # Apply tenant migrations
make db-dump                    # Logical DB backup (mandatory before schema/data mutations)
make setup                      # Full local dev setup (rund + m + seeders)
make link-skills                # Link core skills into .agents/skills/
poetry run pre-commit run --all-files   # Run on host before finishing
# Changed-files quality gate (PHASE=done before finishing; requires ruff in backend venv):
RUFF="poetry -C backend run ruff" GATE_CONFIG=backend/core-common-django-apps/ruff.gate.toml \
  HANDOFF_CHECK=backend/core-common-django-apps/scripts/check_handoff.py \
  DOCS_CHECK=backend/core-common-django-apps/scripts/check_docs.py \
  backend/core-common-django-apps/scripts/quality_gate.sh
```

**Destructive, never run without explicit approval:** `db-destroy`, `clean`, `clean-setup`, `cbr`, `db-delete`, `db-restore`, `db-volume-restore`.

---

## 5. Skills

Skills live in `.agents/skills/` (mostly symlinked from `backend/core-common-django-apps/.agents/skills/`). Load only what the task needs.

- **Always load at session start:** `vcs-workflow`, `graphify`.
- **Load for any code change (pick one workflow):** `backend-bugfix` (tier S) or `backend-feature-lifecycle` (sizes S/M/L).
- **Load by file type:** `backend-code-style` (any Python change), `backend-ui-templates` (any Jinja/CSS/JS/label/static-asset change).
- **Load for tier M or L relay:** `orchestrate-subagents` (never for tier S).
- **Load when crossing into the submodule:** `core-boundary`.
- **Load only when the step needs it:** `backend-pytest`, `backend-e2e-test`, `backend-doc-string`, `backend-docs`, `create-django-app`, `add-seeder`.

Note: `resolve-core-issue` is core-only (`.no-link`) and is not linked into host `.agents/skills/`.

---

## 6. Documentation

- **Agent planning & handoff records:** `docs/<feature-slug>/analysis.md` and `docs/<feature-slug>/handoff.md` for Tier M/L tasks (kept after merge; see `docs/Readme.md`). Tier S tasks create neither. Never put agent notes in `Readme.md`.
- **Human-readable docs:** App-adjacent `Readme.md` files (`backend/apps/transit/Readme.md`, `backend/apps/users/Readme.md`, `backend/Readme.md`). Update them in the same change that alters documented behavior.
