# Handoff from Dev A (6 December 2026)

For Dev B and Dev B's AI agent. The platform side is finished and the backend is deployed.
Delete items here as they are done.

## What is live

| Piece | Where | Notes |
|---|---|---|
| API + scan worker | `https://veylith-api.onrender.com` | Render free web service, built from `api/Dockerfile`, Singapore, auto-deploys on every merge to `main`. Health: `/api/health`. API docs: `/docs`. The bare address and page routes answer `{"detail":"Not Found"}`: it has no pages. |
| Database | Neon Postgres, Singapore | Direct connection (no pooler). Tables are created by `alembic upgrade head` when the container starts. |
| Uptime pinger | UptimeRobot, free plan | Keyword monitor on `/api/health` every 5 minutes (looks for `ok`), so Render does not sleep and miss webhooks. |
| Web app | **not deployed yet** | See step 1. There is no Vercel project and no Vercel URL yet. |

The full flow was tested locally on 6 December: GitHub sign-in, repo list, connect (webhook
install + initial scan), push webhooks via smee, and all three scanners producing findings
with new/existing states and scores.

## Everything left before the project is done

| # | Task | Who | Depends on |
|---|---|---|---|
| 1 | Deploy `web/` to Vercel | Dev B | nothing, can start now |
| 2 | Production GitHub OAuth App + final Render variables | Dev A | the Vercel URL from 1 |
| 3 | Switch the dashboard to generated API types | Dev B | nothing |
| 4 | Links to `/connect` and from the home page | Dev B | nothing |
| 5 | Live end-to-end test | both | 1 and 2 |
| 6 | Demo repo, README with screenshots, demo video, polish | Dev B | 5 |
| 7 | Merge the open Dev A branches (below) | Dev A | nothing |

### 1. Deploy `web/` to Vercel (Dev B)

1. vercel.com → Add New… → Project → import `joshuakevin612/Veylith`.
2. Root Directory: `web`. Framework preset: Next.js. Default build and install commands.
3. Environment variables, set *before* the first build:
   - `API_URL=https://veylith-api.onrender.com`
   - `NEXT_PUBLIC_USE_MOCKS=0`

   `next.config.ts` reads `API_URL` when it builds the `/api/*` rewrite, so changing it later
   needs a redeploy.
4. Deploy, then check `https://<vercel-url>/api/health` answers `{"status":"ok"}` (that proves
   the rewrite to Render works).
5. Send Dev A the production URL (e.g. `https://veylith-xyz.vercel.app`). Use the stable
   production domain, not a per-deployment preview URL.

### 2. Production OAuth App and Render variables (Dev A, after step 1)

1. github.com/settings/developers → OAuth Apps → New OAuth App:
   - Name `Veylith`, Homepage `https://<vercel-url>`,
   - Callback `https://<vercel-url>/api/auth/github/callback`.
   The callback goes through Vercel, so the session cookie stays first-party.
2. Generate a client secret.
3. On Render → `veylith-api` → Environment, set `WEB_URL=https://<vercel-url>` (no trailing
   slash), `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET`, then save and redeploy.
   `WEB_URL` starting with `https://` also turns on the `Secure` flag on the session cookie.
4. Check: `https://<vercel-url>/api/auth/github/login` redirects to GitHub with the new
   client id.

Already set on Render: `DATABASE_URL`, `SESSION_SECRET`, `TOKEN_ENCRYPTION_KEY`,
`RUN_WORKER=1`, `WEBHOOK_URL=https://veylith-api.onrender.com/api/webhooks/github`
(webhooks go straight to Render, not through Vercel).

### 3. Switch the dashboard to generated types (Dev B)

`api/openapi.json` and `web/lib/api/schema.d.ts` now cover every endpoint. Replace the
imports of `web/lib/api/contract-draft.ts` (used in `lib/api/client.ts`,
`lib/api/mocks/index.ts`, `components/dashboard/findings.tsx`, `trend-chart.tsx`, `ui.tsx`)
with the generated types, then delete the draft.

### 4. Links (Dev B)

The repo picker lives at `/connect`. The empty dashboard ("No repositories yet" in
`components/dashboard/overview.tsx`) and the dashboard nav have no link to it yet.
`web/app/page.tsx` (home) has no link to `/login` or `/dashboard` either.

### 5. Live end-to-end test (both)

From PLAN.md, "End-to-end": on the deployed site sign in, connect the demo repo, and push a
commit with a fake key (built so GitHub push protection does not block it, e.g. a
hard-coded `db_password = "..."`), a vulnerable dependency pin (e.g. `requests==2.19.0`) and
an `eval(input())`. All three should appear within about a minute with the correct file and
line. Push the fixes and check they turn `fixed` and the score rises.

### 6. Rest of Dev B's M5

Public demo repo, README with screenshots, demo video, empty/loading/error states and
responsive polish.

### 7. Open Dev A branches

- `a/handoff-docs`: this file and the closed-out `HANDOFF_FOR_DEV_A.md`.
- `a/health-head`: `/api/health` also answers `HEAD` (free uptime monitors use it). Optional;
  the keyword monitor already works without it.

## Good to know

- **Cold starts:** the first request after a long idle can still take ~30 s.
- **Local run without Python on the host:** `docker compose up -d`, then
  `docker build -t veylith-api api` and
  `docker run --rm --env-file api/.env -e DATABASE_URL=postgresql+psycopg://veylith:veylith@host.docker.internal:5432/veylith -p 8000:8000 veylith-api`.
  Inside the container `localhost` is the container itself, hence `host.docker.internal`.
  `--env-file` is read only when the container is created, so re-create it after editing
  `api/.env` (`docker restart` keeps the old values).
- **Local webhooks:** `npx smee-client --url <your smee channel> --target http://localhost:8000/api/webhooks/github`,
  and the same smee URL in `WEBHOOK_URL`.
- `npm install` reports audit warnings. Do not run `npm audit fix` (it rewrites the shared
  lockfile); handle dependency bumps in their own agreed PR.
