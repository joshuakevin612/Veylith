"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import type { components } from "@/lib/api/schema";

type GithubRepo = components["schemas"]["GithubRepo"];
type Repo = components["schemas"]["Repo"];

const CARD = "rounded-lg border border-zinc-200 p-4 dark:border-zinc-800";
const MUTED = "text-sm text-zinc-600 dark:text-zinc-400";
const BUTTON =
  "rounded-md border border-zinc-300 px-3 py-1.5 text-sm font-medium hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:hover:bg-zinc-900";

class HttpError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function call<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const detail = await res.json().then((b) => b?.detail, () => undefined);
    throw new HttpError(res.status, typeof detail === "string" ? detail : `Request failed (${res.status})`);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

type Data = { available: GithubRepo[]; connected: Repo[] };

async function load(): Promise<Data> {
  const [available, connected] = await Promise.all([
    call<GithubRepo[]>("/api/github/repos"),
    call<Repo[]>("/api/repos"),
  ]);
  return { available, connected };
}

export function RepoPicker() {
  const [data, setData] = useState<Data>();
  const [error, setError] = useState<HttpError>();
  const [busy, setBusy] = useState<number>();
  const [filter, setFilter] = useState("");

  const refresh = useCallback(() => {
    load().then(
      (d) => { setData(d); setError(undefined); },
      (e: HttpError) => setError(e),
    );
  }, []);

  useEffect(refresh, [refresh]);

  async function toggle(repo: GithubRepo) {
    setBusy(repo.github_repo_id);
    try {
      if (repo.connected) {
        const ours = data?.connected.find((r) => r.full_name === repo.full_name);
        if (ours) await call(`/api/repos/${ours.id}`, "DELETE");
      } else {
        await call<Repo>("/api/repos", "POST", { github_repo_id: repo.github_repo_id });
      }
      refresh();
    } catch (e) {
      setError(e as HttpError);
    } finally {
      setBusy(undefined);
    }
  }

  if (error?.status === 401) {
    return (
      <div className={`${CARD} flex flex-col items-center gap-3 py-10 text-center`}>
        <p className="font-medium">You are signed out</p>
        <a className={BUTTON} href="/api/auth/github/login">Sign in with GitHub</a>
      </div>
    );
  }
  if (!data) {
    if (error) return <p role="alert" className={MUTED}>{error.message}</p>;
    return <p role="status" className={MUTED}>Loading your repositories…</p>;
  }

  const query = filter.trim().toLowerCase();
  const shown = data.available.filter((r) => r.full_name.toLowerCase().includes(query));
  const byName = new Map(data.connected.map((r) => [r.full_name, r]));

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Connect repositories</h1>
          <p className={MUTED}>
            Veylith installs a push webhook and scans each repository you connect. Only
            repositories you administer are listed.
          </p>
        </div>
        <Link href="/dashboard" className={BUTTON}>Go to dashboard</Link>
      </div>
      {error && <p role="alert" className="text-sm text-red-700 dark:text-red-400">{error.message}</p>}
      <input
        type="search"
        placeholder="Filter repositories"
        aria-label="Filter repositories"
        value={filter}
        onChange={(e) => setFilter(e.target.value)}
        className="rounded-md border border-zinc-300 bg-transparent px-3 py-1.5 text-sm dark:border-zinc-700"
      />
      {shown.length === 0 ? (
        <p className={MUTED}>No repositories found.</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {shown.map((repo) => {
            const ours = byName.get(repo.full_name);
            return (
              <li key={repo.github_repo_id} className={`${CARD} flex items-center justify-between gap-3`}>
                <span className="flex min-w-0 flex-col">
                  <span className="truncate font-medium">{repo.full_name}</span>
                  <span className={MUTED}>
                    {repo.private ? "Private" : "Public"} · {repo.default_branch}
                  </span>
                </span>
                <span className="flex shrink-0 items-center gap-2">
                  {ours && <Link href={`/dashboard/repos/${ours.id}`} className="text-sm underline">View</Link>}
                  <button
                    type="button"
                    className={BUTTON}
                    disabled={busy !== undefined}
                    onClick={() => toggle(repo)}
                  >
                    {busy === repo.github_repo_id ? "Working…" : repo.connected ? "Disconnect" : "Connect"}
                  </button>
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
