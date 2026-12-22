# LoadShare Agent Context & Knowledge Base (`docs/`)

> [!IMPORTANT]
> **Agent Context Only**: The files in `docs/` are structured specifically for **AI agent context**, historical memory, feature design decisions, and technical specifications.
>
> **Human & Developer Documentation**: Architecture guides, setup guides, and human-readable operational documentation stay directly alongside the code as `Readme.md` files (e.g., [`backend/Readme.md`](../backend/Readme.md), [`frontend/Readme.md`](../frontend/Readme.md), and app-level `Readme.md` files inside `backend/core-common-django-apps/core/apps/`).

---

## 1. Directory Structure Standards

Every feature, subsystem, or architectural initiative has its own dedicated directory under `docs/`. When future agents work on a task, they must consult and update the corresponding feature directory:

```text
docs/
├── Readme.md                          # Root index & agent operating guidelines (this file)
├── <feature_slug>/                    # Dedicated per-feature directory
│   ├── analysis.md                    # Planning rationale, decisions, and concerns (kept after merge)
│   ├── handoff.md                     # Tier M/L role handoff, Change list, DoD evidence, and Retro (kept after merge)
│   └── <topic_or_roadmap>.md          # Technical specifications, state machines, and migration plans
```

### File Conventions for Agents

1. **`analysis.md`**:
   - Created during Tier M/L planning (after decisions are settled with the user).
   - Answers: goal, settled decisions (`D1..Dn`), tenancy, data/migrations, async/retries, failure policy, permissions, logging/PII, compatibility.
   - Edited in place — never appended with redundant conversational logs.
2. **`handoff.md`**:
   - Created during Tier M/L planning from `backend-feature-lifecycle/templates/handoff-{M,L}.md`.
   - Shared memory for relay roles; committed with the plan and kept after merge (only `Retro` changes post-merge).
   - Tier S tasks do not create `analysis.md` or `handoff.md`.
3. **Per-feature Specialized Specs**:
   - Deep architectural roadmaps, regex dictionaries, or migration playbooks belong in named markdown files within the feature folder (e.g., `docs/ocr_service/roadmap.md`).
   - Historical `docs/<feature>/analysis.md` records from earlier tasks remain untouched.

---

## 2. Feature Directory Index

| Directory | Feature Domain | Key Documents & Agent Context |
|---|---|---|
| [`users_model_swap/`](./users_model_swap/) | Host User Model Swap & Permissions | [Analysis](./users_model_swap/analysis.md), model hierarchy, role flags, DRF permissions |
| [`repo-alignment-cleanup/`](./repo-alignment-cleanup/) | Repo Alignment & Cleanup | [Analysis](./repo-alignment-cleanup/analysis.md), agent instructions/skills cleanup, test & UI alignment |
| [`ocr_service/`](./ocr_service/) | Document OCR Engine & KYC Scanning | [Roadmap](./ocr_service/roadmap.md), [Migration Plan](./ocr_service/core-migration-ocr-service.md), engine heuristics, regex patterns |
| [`landing_page/`](./landing_page/) | Host Landing Page & UI Shell | Component architecture, bilingual cookie persistence, corridor cleanup, theme overrides |
| [`customer_api/`](./customer_api/) | CRM Customer Entity & Endpoints | Customer profile API, relational scoping, authentication context |
| [`product_specs/`](./product_specs/) | System Requirements & POC Scope | [Initial Plan](./product_specs/initial_plan.md), [Requirements](./product_specs/NIL_broader_requirements.md) |

---

## 3. Rules for AI Agents

1. **Check Existing Context**: Before authoring new endpoints or services, search `docs/<feature>/` and the `core-common-django-apps` submodule to prevent creating shadow models or duplicate APIs.
2. **Keep Docs Clean**: Do not pollute `docs/` with root-level scratch files. Every new document must be placed into a feature-specific directory.
3. **Synchronize Human Docs**: When modifying functionality, update the relevant `Readme.md` in the feature codebase alongside updating the agent context in `docs/`.
