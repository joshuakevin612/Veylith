# Handoff from Dev A (6 December 2026)

For Dev B and Dev B's AI agent. The platform side is finished and the backend is deployed.
Delete items here as they are done.

## What is live

| Piece | Where | Notes |
|---|---|---|
| API + scan worker | `https://veylith-api.onrender.com` | Render free web service, built from `api/Dockerfile`, Singapore. Health: `/api/health`. API docs: `/docs`. The bare address and page routes answer `{"detail":"Not Found"}`: it has no pages. |
| Database | Neon Postgres, Singapore | Tables are created by `alembic upgrade head` when the container starts. |

The full flow was tested locally on 6 December: GitHub sign-in, repo list, connect (webhook
install + initial scan), push webhooks via smee, and all three scanners producing findings
with new/existing states and scores.

## Your next steps

1. **Deploy `web/` to Vercel.** Import the repo, Root Directory `web`, framework Next.js.
   Environment variables (set them *before* the first build):
   - `API_URL=https://veylith-api.onrender.com`
   - `NEXT_PUBLIC_USE_MOCKS=0`

   `next.config.ts` reads `API_URL` when it builds the `/api/*` rewrite, so changing it later
   needs a redeploy. Send Dev A the production URL (e.g. `https://veylith-xyz.vercel.app`).
2. **Wait for Dev A** to create the production GitHub OAuth App with that URL and set
   `WEB_URL`, `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET` on Render. Sign-in on the live
   site works only after that. The OAuth callback is `<web URL>/api/auth/github/callback`, so
   it goes through Vercel and the session cookie stays first-party.
3. **Switch the dashboard to generated types.** `api/openapi.json` and
   `web/lib/api/schema.d.ts` now cover every endpoint. Replace the imports of
   `web/lib/api/contract-draft.ts` (used in `lib/api/client.ts`, `lib/api/mocks/index.ts`,
   `components/dashboard/findings.tsx`, `trend-chart.tsx`, `ui.tsx`) with the generated types,
   then delete the draft.
4. **Links to the repo picker.** It lives at `/connect`. The empty dashboard ("No repositories
   yet" in `components/dashboard/overview.tsx`) and the dashboard nav have no link to it yet.
   `web/app/page.tsx` (home) has no link to `/login` or `/dashboard` either.
5. **Live end-to-end test, together** (PLAN.md, "End-to-end"): on the deployed site sign in,
   connect the demo repo, push a fake key built so push protection does not block it, a
   vulnerable dependency pin and an `eval(input())`; all three should appear within about a
   minute; push the fixes and check they turn `fixed` and the score rises.
6. Then the rest of your M5: public demo repo, README with screenshots, demo video,
   empty/loading/error states and responsive polish.

## Good to know

- **Cold starts:** Render's free service sleeps when idle. Dev A is adding an uptime pinger on
  `/api/health`; the first request after a long idle can still take ~30 s.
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
