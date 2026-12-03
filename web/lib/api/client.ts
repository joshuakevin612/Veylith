import type { Finding, Repo, Scan, Summary, TrendPoint } from "./contract-draft";
import { mockRequest } from "./mocks";

const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "1";

export class ApiError extends Error {
  constructor(public status: number) {
    super(`Request failed (${status})`);
  }
}

async function request<T>(path: string, method: "GET" | "POST" = "GET"): Promise<T> {
  if (USE_MOCKS) return mockRequest(path, method) as T;
  const res = await fetch(path, { method });
  if (!res.ok) throw new ApiError(res.status);
  return (await res.json()) as T;
}

export async function loadOverview() {
  const [summary, repos] = await Promise.all([
    request<Summary>("/api/dashboard/summary"),
    request<Repo[]>("/api/repos"),
  ]);
  return { summary, repos };
}

export async function loadRepo(id: string) {
  const base = `/api/repos/${encodeURIComponent(id)}`;
  const [repo, scans, findings, trends] = await Promise.all([
    request<Repo>(base),
    request<Scan[]>(`${base}/scans`),
    request<Finding[]>(`${base}/findings`),
    request<TrendPoint[]>(`${base}/trends`),
  ]);
  return { repo, scans, findings, trends };
}

export function startScan(id: number) {
  return request<Scan>(`/api/repos/${id}/scan`, "POST");
}

export const isActive = (scan: Scan | null | undefined) =>
  scan?.status === "queued" || scan?.status === "running";
