---
name: core-boundary
description: Use when a failing test, error or intended edit has its root cause inside the core submodule (backend/core-common-django-apps), when the user asks for a change in core, or when resuming a task blocked on a core issue. Decides host override vs core issue, files a host-neutral issue, parks the task, and handles the bump after core merges. The core submodule is never edited from a host session.
---

# Core boundary

Core is a generic framework used by several projects and is going public. A host session never changes it. Core changes happen in a separate session, in a separate clone, as a separate PR.

## Hard stops
- Do not edit, stash, checkout files in, or commit inside `backend/core-common-django-apps/`.
- A user saying "you may edit core this session" does not change this. Reply that core changes go through the handoff below and prepare it. Only the user changing the permission settings does.
- Reading core, running graphify on it, and running tests that exercise it are fine.

## Triggers (stop and load this skill)
- A traceback or failing assertion points into a core file.
- You are about to add a field, branch, flag or special case to a core file.
- Core has no extension point for what the host needs.
- You are about to copy a large chunk of core into the host to change it.

## Step 1: Diagnose (read-only)
1. Confirm the root cause is in core, not in how the host calls it.
2. Look for an extension point first: registry (`unregister`/`register`), settings key, swappable model, signal, subclassing, a `get_*` hook. Search the host for an existing override of the same kind and copy that pattern.

## Step 2: Recommend a route, then ask
Ask the user with a short question. Put your recommendation first, with one line of reasoning.

| Situation | Route |
| --- | --- |
| An extension point exists and the need is specific to this host | **A. Host override** |
| No extension point, or any host would hit this, or the override means copying core code | **B. Core issue, task blocked** |
| Core fix is right but the task should not stall | **C. Host workaround + core issue** |

### A. Host override
Implement in the host under the normal workflow skill. Nothing else here.

### B. Core issue, task blocked
1. Draft the issue from core's `host-request` template. Follow the neutrality rules below. **Show the draft to the user and wait for approval.**
2. Create it: `gh issue create --repo <owner>/<core-repo> --title "<title>" --body-file <file> --label host-request`
3. Park the task: in `docs/<slug>/analysis.md` record `blocked-by: <core-repo>#N`, what is done, what resumes after the bump.
4. Give the user the handoff prompt (below). Stop. Do not write workaround code in B.

### C. Host workaround + core issue
1. File the issue as in B.
2. Implement the smallest host workaround. Mark it: `# shortcut: workaround for <core-repo>#N, remove after core bump`.
3. Record the issue number and the workaround location in `docs/<slug>/analysis.md`.

## Issue neutrality rules (the core repo is public)
The issue states a limitation of core, not a need of this host.
- **No host vocabulary:** product or company names, domain terms (for example roles or business objects), customer data, internal URLs, hostnames, secrets, host file paths or settings values. Use placeholders: "an extra boolean field on the user model".
- **Self-test:** would this read sensibly to a project in an unrelated domain? If not, rewrite it.
- **Reproduce with core only:** steps that work in core's own `sample_project`, or an abstract snippet. Not from the host test suite.
- Describe the problem and constraints, not the host's solution. Include alternatives considered and why a host override is not enough.
- Never paste logs or tracebacks without removing host paths and data.

## Handoff prompt (give this to the user for a separate session)
```
Work in a standalone clone of <owner>/<core-repo>, outside any host project.
Load the resolve-core-issue skill and resolve <owner>/<core-repo>#N.
Use no context other than the issue. If you run containers, set a distinct
COMPOSE_PROJECT_NAME and non-default ports so they do not collide with another stack.
Return the PR URL.
```

## Resuming after core merges
1. Confirm the core PR is merged: `gh pr view <n> --repo <owner>/<core-repo> --json state,mergeCommit`.
2. Bump only to a commit that is on core's `main`: fetch in the submodule and check out that commit. Do not edit anything inside it.
3. Run the host tests. Remove the route-C workaround and its `shortcut:` comment.
4. Commit the pointer on its own: `chore: bump core to <sha> (<core-repo>#N)`.
5. Update `docs/<slug>/analysis.md` and continue the parked task.

You may check out the open PR branch locally to try it. **Never commit that pointer**: a squash merge removes that commit and leaves the host pointing at nothing. Restore the pointer before committing.

## Pre-flight before ending any session that touched the boundary
`git -C backend/core-common-django-apps status --porcelain` is empty, and `git diff` shows no submodule pointer change unless this was a bump.
