# Handoff from Dev B (3 December 2026)

For Dev A and Dev A's AI agent. Dev B's scanners and dashboard are written; deployment and
the switch to the real API wait for the platform side. Delete items here as they are done.

**Status, 6 December 2026: every item for Dev A is done.** The API contract is in
`api/openapi.json`, the worker and tarball rules below are implemented, and the backend is
deployed. What Dev B needs next is in [HANDOFF_FOR_DEV_B.md](HANDOFF_FOR_DEV_B.md).

## Done (kept as a record)

- Pull requests 1, 3 and 4 were exercised by running the full flow end to end on
  6 December (all three scanners produced findings); they were not reviewed line by line.
- Worker: the tarball's top-level folder is passed to `run_scan`; an OSV.dev failure marks
  the scan `failed`, never clean; each scan has an overall time limit (300 s) and archive
  limits (size, file size, file count); symlinks, `..` and absolute paths are rejected; file
  content is not logged.
- API contract: Pydantic response models for every endpoint the dashboard uses, with the
  behaviour listed in the old proposal (scans newest first, trends oldest first, findings
  include `fixed`, `POST /api/repos/{id}/scan` returns the queued scan, `401` when signed out).
- Sign-in sends users to `/dashboard`. The repo picker is at `/connect`.

## Still worth knowing

- Fingerprints are distinct for repeated findings in one file. If the first of several
  identical ones is removed, the diff gets the count right but may mark another as fixed.

## Differences from `docs/PLAN.md`

- No new packages: polling and charts are hand-written instead of TanStack Query, Recharts
  and shadcn/ui.
- Findings and trends are sections of the repository page, not separate pages.
