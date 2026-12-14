# Repo Alignment & Cleanup — Analysis

## 1. Goal & Scope

Align the LoadShare host repository (`ride-share-app-django`) with the conventions, agent instructions, testing standards, and template architecture of `backend/core-common-django-apps` (`AGENTS.md`, `backend-pytest`, `core/templates/Readme.md`).

- **Input / Output:** No new runtime APIs or DB schema changes. Changes are confined to agent instructions/skills, test suite structure/factories, and Jinja2/static UI templates.
- **Reuse vs New:** Reuse core's `AGENTS.md`, `core/templates/core/views/auth_view.jinja`, `core/static/core/css/variables.css`, and `factory_boy` patterns.
- **Database / Migrations / Caching / Async / Tenancy:** N/A for Phase 1. Phase 2 adds tenant-isolation test coverage and `django_capture_on_commit_callbacks` without altering production schema or tasks.
- **Failure Policy / Retries / Logging:** N/A (tooling, tests, and templates only).
- **Backup Need:** N/A (no migrations or database mutations).
- **Docs Impact:** Update root `AGENTS.md`, `docs/Readme.md`, and `backend/Readme.md` if template/test layout changes.

---

## 2. Phased Plan

### Phase 1 — Agent Instructions, Skills & `plans/` Cleanup
- **Remove experimental skills & artifacts:** Delete `.agents/plugins/marketplace.json`, `.agents/rules/ponytail.md`, `.agents/skills/ponytail*`, `.agents/skills/agy-design-taste/`, `.agents/skills/emil-*`, and `plans/`.
- **Update `AGENTS.md`:**
  - Remove `## 9. Ponytail (lazy senior dev mode)` and redundant boilerplate.
  - Defer generic framework rules (rules 1–15, workflow skill routing) to `backend/core-common-django-apps/AGENTS.md` so host and core never drift.
  - Fix Make variables (`TEST_DIR=<path>`, `make setup`, `make link-skills`) and clarify `poetry run pre-commit run --all-files` runs on host.
  - Retain LoadShare-specific context (POC scope, PostGIS, `apps/transit`, `apps/users`, `overrides/`, `core-boundary`).

### Phase 2 — Backend Tests Alignment
- **Add `backend/apps/users/factories.py`:** `UserFactory` using `get_user_model()`.
- **Eliminate raw `objects.create` / `create_user` in tests:** Update `test_users.py`, `test_views.py`, `transit/test_api.py`, and `transit/test_models.py` to use `factory_boy` factories.
- **Remove internal `queue_task` mocking:** Replace `patch("...queue_task")` in `transit/test_fsm_services.py` with `django_capture_on_commit_callbacks(execute=True)` and/or eager Celery assertions.
- **Add tenant isolation test:** Verify `apps.transit` records in tenant A are invisible from tenant B.
- **Align directory layout:** Group root `backend/tests/test_*.py` into app-scoped folders (`tests/users/`, `tests/overrides/`, etc.) per `backend-pytest`.

### Phase 3 — UI & Templates Cleanup
- **Retire `core@9da4319` shims:** Remove temporary `backend/templates/core/` and `backend/static/core/` shims added in `75639ee`, plus legacy `backend/templates/views/otp_login_template.jinja`.
- **Adopt core `auth_view.jinja`:** Route unauthenticated login/signup through core's `LoginView` / `auth_view.jinja` (`auth_mode="otp_only"`, LoadShare branding & `en`/`hi` labels).
- **Decide authenticated UI scope (at Phase 3 gate):**
  - *Option A (Recommended):* Rebuild a minimal authenticated dashboard using core's `variables.css` + `micros/` components with zero inline JS/`onclick`, retiring `user_landing_page.jinja` and `static/{css,js}/` sprawl.
  - *Option B:* Keep SSR to `auth_view.jinja` + Django Admin (`admin_settings`), deferring sender/driver UI to `frontend/` / Android.

---

## 3. Open Risks & Notes

- `backend/core-common-django-apps` is currently checked out on `chore/remove-ponytail` (`b705332`) instead of `main` (`c062d2d`). Do not stage or commit the submodule pointer until `chore/remove-ponytail` merges to core `main`.
