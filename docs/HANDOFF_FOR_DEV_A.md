# Handoff from Dev B (3 December 2026)

For Dev A and Dev A's AI agent. Dev B's scanners and dashboard are written; deployment and
the switch to the real API wait for the platform side. Delete items here as they are done.

## Pull requests and merge order

1. `b/secrets-scanner` (secrets scanner, `npm run typecheck` now runs `next typegen` first)
2. `b/deps-sast-scanners` (dependency and SAST scanners), stacked on 1
3. `b/dashboard` (dashboard on mock data), stacked on 1

2 and 3 target `b/secrets-scanner`. After 1 is squash-merged, retarget them to `main` and
merge `main` into each; if files added in 1 conflict, keep the branch's version.

## Worker (`worker.py`, `services/tarball.py`)

- A GitHub tarball has one top-level folder (`owner-repo-sha/`). Pass **that folder** to
  `run_scan`, or every `file_path` and GitHub link will be wrong.
- `run_scan` **raises** if OSV.dev cannot be reached. Mark the scan `failed`; never treat it
  as clean, or findings will look fixed. The worker needs outbound HTTPS to `api.osv.dev`.
- Enforce an overall time and size limit per scan. The scanners only cap single files.
- Reject symlinks, `..` and absolute paths when extracting.
- Do not log file content from exceptions.
- Fingerprints are distinct for repeated findings in one file. If the first of several
  identical ones is removed, the diff gets the count right but may mark another as fixed.

## API contract needed (proposal)

`openapi.json` only has `/api/health`, so the dashboard uses hand-written types in
`web/lib/api/contract-draft.ts` (on `b/dashboard`). Please turn them into Pydantic response
models, or say what should differ, in a contract PR. Behaviour the dashboard assumes:

- `GET /api/repos/{id}/scans`: newest first.
- `GET /api/repos/{id}/trends`: finished scans, oldest first.
- `GET /api/repos/{id}/findings`: findings of the latest finished scan, **including** those
  with `state: "fixed"`. The dashboard filters on the client.
- `POST /api/repos/{id}/scan`: returns the queued scan.
- `401` when signed out. The dashboard links to `/api/auth/github/login`.

After that PR: run the export and `gen:api` commands from `CLAUDE.md`, then Dev B swaps the
draft types for the generated ones and sets `NEXT_PUBLIC_USE_MOCKS=0`.

## Pages

- Dashboard routes are `/dashboard` and `/dashboard/repos/{id}`. Send users to `/dashboard`
  after sign-in.
- `web/app/page.tsx` has no link to the dashboard yet.
- Tell Dev B the repo picker's route so the empty dashboard and the nav can link to it.
- Score grades used by the web app: A 90+, B 80+, C 70+, D 60+, otherwise F.

## Differences from `docs/PLAN.md`

- No new packages: polling and charts are hand-written instead of TanStack Query, Recharts
  and shadcn/ui.
- Findings and trends are sections of the repository page, not separate pages.

## Still open for Dev B, after the platform is ready

Switch to the real API, end-to-end test, frontend deployment (`API_URL`,
`NEXT_PUBLIC_USE_MOCKS=0`), public demo repo, README screenshots, demo video.
