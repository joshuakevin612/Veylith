# Next features: who does what

Agreed plan for the work after M5. **Nothing here is built yet.**

- **Harsha** = Dev A (platform: database, API, worker, GitHub, sign-in).
- **Joshua** = Dev B (scanners and dashboard).

For AI agents: find out which of the two you are working for, do only that person's tasks, and follow the ownership map and contract rules in [CLAUDE.md](../CLAUDE.md). Tick a box in the PR that completes it.

## Decisions already made

- Stay with the OAuth App. No GitHub App for now.
- Scanners stay our own code. No Semgrep and no AI review.
- Users may add their own personal access token after signing in. This is not their own OAuth App.

## Order of work

Do the steps in this order. Inside a step, Harsha's part usually has to land first.

| Step | Feature | Harsha | Joshua |
|---|---|---|---|
| 1 | Branch scanning | H1 | J1 |
| 2 | Confidence, triage, grouping | H2, then | J2 |
| 3 | Cleanup, logout, account deletion | H3 | J3 |
| 4 | Better code checks | | J4 |
| 5 | More lockfiles | | J5 |
| 6 | PR status checks | H4 | |
| 7 | Own token | H5 | J6 |

**Contract changes get their own small PR, agreed first.** For API changes, Harsha opens a PR with the response models, routes, `openapi.json` and `schema.d.ts` before the logic. New required response fields break `web/lib/api/mocks/`, so agree the mock update in that same PR. Joshua can then build against mocks (`NEXT_PUBLIC_USE_MOCKS=1`).

Merging to `main` deploys the API to Render and runs new migrations there.

## Harsha's tasks (Dev A)

### H1. Branch scanning, backend

Users can scan one branch, scan all branches, and opt in per repo to scan pushes on every branch (off by default).

- [ ] Migration: `repositories.scan_all_branches` (bool, default false). `scans.branch` already exists.
- [ ] `services/github.py`: add paginated `list_branches`; reuse `branch_head`.
- [ ] `GET /api/repos/{id}/branches`: name, head SHA, last scan.
- [ ] `POST /api/repos/{id}/scan?branch=`: default branch if omitted; cooldown per branch.
- [ ] `POST /api/repos/{id}/scan-all`: at most 20 branches; report skipped ones.
- [ ] `PATCH /api/repos/{id}`: the all-branches switch.
- [ ] `?branch=` on findings, scans and trends.
- [ ] `routers/webhooks.py`: accept any `refs/heads/*` when the switch is on; still ignore tags and deletions.
- [ ] `worker.save_results`: compare with the previous scan **of the same branch**. A branch's first scan compares with the default branch.
- [ ] `services/scans.py`: `latest_scan` takes a branch; `queue_scan` de-duplicates on branch too.
- [ ] `repo_out`, dashboard summary and `catch_up` use the default branch only.
- [ ] Keep findings for only the last 20 scans per repo and branch.
- [ ] Webhook rate limit: proxy headers are not trusted in `api/Dockerfile`, so callers likely share one limit on Render. Check and fix.

### H2. Confidence and triage, backend

- [ ] Migration: `findings.confidence` with server default `medium`. **This must be merged before Joshua adds the field to the scanner `Finding`**, because the worker passes every scanner field into the database row.
- [ ] Migration: table `finding_triage` (repository_id, fingerprint, status `ignored` or `false_positive`, note, created_at; unique on repository and fingerprint), so a decision survives rescans and applies to all branches.
- [ ] `PUT` and `DELETE /api/repos/{id}/triage`, taking a list of finding IDs (one finding or a whole group). Filter by the signed-in user.
- [ ] API `Finding` gains `confidence` and `triage`.
- [ ] Triaged findings leave counts and score. On change, recompute the latest scan of each branch; leave older trend points.

### H3. Cleanup and safety, backend

- [ ] Disconnect must still deactivate the repo when GitHub refuses to delete the webhook, and say the hook may need removing by hand.
- [ ] Worker deletes `webhook_deliveries` rows older than 7 days, once a day.
- [ ] `DELETE /api/me`: remove webhooks and revoke the GitHub authorisation where possible, then delete the user and everything under it.
- [ ] Migration `users.session_version`, stored in the session token and checked in `current_user`; logout raises it. Everyone signs in again once.

### H4. PR status checks

- [ ] After a scan, post a commit status (`pending`, then `success` or `failure`) linking to the results.
- [ ] Fail only on new critical or high findings that are not triaged and not low confidence.
- [ ] Works only with the all-branches switch on. PRs from forks are not covered.

### H5. Own token, backend

- [ ] Migration: nullable `users.personal_token`, encrypted with `security.encrypt`.
- [ ] `PUT` and `DELETE /api/me/github-token`. Check with `github.get_user` that the token belongs to the signed-in user. Never return or log it. `Me` gets `has_personal_token`.
- [ ] One `github_token(user)` helper replaces every `decrypt(user.access_token)`. A rejected token is an error; do not fall back silently.

### Harsha, by hand (not for an AI agent)

- [ ] Optional: the production OAuth App is under Harsha's GitHub account, so the sign-in screen shows that name. To change it, transfer the app to Joshua or to a Veylith organisation. If a new app is made instead, update `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET` on Render.

## Joshua's tasks (Dev B)

### J1. Branch scanning, dashboard (after H1)

- [x] Branch picker, "Scan all branches" button, and the all-branches switch.

### J2. Confidence, triage and grouping (after H2)

- [x] Contract PR: `confidence` (`high`, `medium`, `low`; default `medium`) on `Finding` in `scanners/base.py`, set per rule. Not part of the fingerprint.
- [x] Dashboard: confidence badge and filter; Ignore, False positive and Undo; triaged findings hidden by default.
- [x] Group the same problem into one row (`components/dashboard/findings.tsx`):
  - Key: scanner + rule_id. For dependencies: the snippet (`name@version`), since one upgrade fixes all its advisories.
  - Row shows title, worst severity, number of places and files, and how many are new.
  - Opening it lists each location with snippet and GitHub link, with previous and next.
  - Fix advice appears once; for dependencies, show the highest fixed version.
  - Filter first, then group. A group of one looks like a normal row.
  - Triage works on one location or the whole group. Only current locations are covered, so new ones still appear.
  - One repo and branch at a time. The score still counts every location.

### J3. Account actions, dashboard (after H3)

- [x] "Delete account" with a confirmation step.
- [x] Show the message when a disconnected repo's webhook could not be removed.

### J4. Better code checks

- [x] First add labelled safe and unsafe examples in `api/tests/fixtures/`, to count false alarms and misses before and after.
- [x] Fewer false alarms: skip `eval` and SQL on variables that are only constants; handle multi-line JS comments; lower confidence in test and example files.
- [x] Fewer misses: SQL built into a variable and run later; `os.system`, `os.popen`, `marshal.loads`, JWT verification off; `rejectUnauthorized: false`, JWT `none`.
- [x] Say in the README that the checks do not follow data across files.

### J5. More lockfiles

- [x] `yarn.lock`, `pnpm-lock.yaml`, `uv.lock` and `go.mod` (OSV ecosystem `Go`) in `scanners/deps/parsers.py`, with tests.

### J6. Own token, settings page (after H5)

- [x] Add and remove the token. List the permissions needed: Contents read, Metadata read, Webhooks read and write, Commit statuses write.
- [x] Say that sign-in still grants the same access; the token only limits what Veylith uses.

## Done when

- Backend tests, ruff, web lint, typecheck and build pass.
- Two branches never diff against each other.
- A push to another branch is scanned only when the switch is on.
- One user cannot triage another user's findings, and triage survives a rescan.
- The same problem in three files shows as one group with three locations.
- No token appears in any response or log.
