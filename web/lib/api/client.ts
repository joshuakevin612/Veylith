import type {
  Branch, Disconnected, Finding, Me, Repo, Scan, ScanAllResult, Summary, TrendPoint, TriageStatus,
} from "./types";
import { mockRequest } from "./mocks";

const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "1";

export class ApiError extends Error {
  constructor(public status: number, detail?: string) {
    super(detail ?? `Request failed (${status})`);
  }
}

async function request<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  if (USE_MOCKS) return mockRequest(path, method, body) as T;
  const res = await fetch(path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const detail: unknown = await res.json().then((b) => b?.detail, () => undefined);
    throw new ApiError(res.status, typeof detail === "string" ? detail : undefined);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

export async function loadOverview() {
  const [summary, repos] = await Promise.all([
    request<Summary>("/api/dashboard/summary"),
    request<Repo[]>("/api/repos"),
  ]);
  return { summary, repos };
}

/** The argument of `loadRepo`: a repository and a branch ("" for the default one). */
export const repoKey = (id: string, branch: string) => JSON.stringify([id, branch]);

export async function loadRepo(key: string) {
  const [id, selected] = JSON.parse(key) as [string, string];
  const base = `/api/repos/${encodeURIComponent(id)}`;
  const repo = await request<Repo>(base);
  const branch = selected || repo.default_branch;
  const query = `?branch=${encodeURIComponent(branch)}`;
  const [scans, findings, trends] = await Promise.all([
    request<Scan[]>(`${base}/scans${query}`),
    request<Finding[]>(`${base}/findings${query}`),
    request<TrendPoint[]>(`${base}/trends${query}`),
  ]);
  return { repo, branch, scans, findings, trends };
}

export const loadBranches = (id: string) =>
  request<Branch[]>(`/api/repos/${encodeURIComponent(id)}/branches`);

export const startScan = (id: number, branch: string) =>
  request<Scan>(`/api/repos/${id}/scan?branch=${encodeURIComponent(branch)}`, "POST");

export const scanAll = (id: number) => request<ScanAllResult>(`/api/repos/${id}/scan-all`, "POST");

export const setScanAllBranches = (id: number, scan_all_branches: boolean) =>
  request<Repo>(`/api/repos/${id}`, "PATCH", { scan_all_branches });

export const disconnectRepo = (id: number) => request<Disconnected>(`/api/repos/${id}`, "DELETE");

const TRIAGE_BATCH = 500; // the API's limit per request

/** Set a decision on findings, or undo it when `status` is null. */
export async function triage(repoId: number, ids: number[], status: TriageStatus | null) {
  for (let start = 0; start < ids.length; start += TRIAGE_BATCH) {
    const finding_ids = ids.slice(start, start + TRIAGE_BATCH);
    await request<Finding[]>(
      `/api/repos/${repoId}/triage`,
      status ? "PUT" : "DELETE",
      status ? { finding_ids, status } : { finding_ids },
    );
  }
}

export const loadMe = () => request<Me>("/api/me");
export const saveToken = (token: string) => request<Me>("/api/me/github-token", "PUT", { token });
export const removeToken = () => request<Me>("/api/me/github-token", "DELETE");
export const signOut = () => request<void>("/api/auth/logout", "POST");
export const deleteAccount = () => request<void>("/api/me", "DELETE");

export const isActive = (scan: Scan | null | undefined) =>
  scan?.status === "queued" || scan?.status === "running";
