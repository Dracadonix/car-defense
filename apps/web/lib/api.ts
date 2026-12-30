"use client";
import useSWR, { mutate, type SWRConfiguration } from "swr";

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details: Record<string, unknown> = {}) {
    super(message);
  }
}

// Held in memory only. It is useless without the HttpOnly session cookie, and the reverse.
let csrf = "";
export const setCsrf = (token: string) => { csrf = token; };

const offline = "The server could not be reached. Check your connection and try again.";

export async function api<T>(path: string, init: { method?: string; body?: unknown; form?: FormData } = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (csrf) headers["X-CSRF-Token"] = csrf;
  if (init.body !== undefined) headers["Content-Type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(`/api${path}`, { method: init.method ?? (init.body !== undefined || init.form ? "POST" : "GET"), headers, body: init.form ?? (init.body !== undefined ? JSON.stringify(init.body) : undefined), credentials: "same-origin" });
  } catch {
    throw new ApiError(0, "offline", offline);
  }
  const data: unknown = res.headers.get("content-type")?.includes("json") ? await res.json() : null;
  if (!res.ok) {
    const e = (data as { error?: { code?: string; message?: string; details?: Record<string, unknown> } } | null)?.error;
    if (res.status === 401 && !path.startsWith("/auth/")) void mutate("/auth/me");
    throw new ApiError(res.status, e?.code ?? "error", e?.message ?? (res.status >= 500 ? "The server had a problem. Try again in a moment." : "The request failed."), e?.details ?? {});
  }
  return data as T;
}

export const post = <T,>(path: string, body: unknown = undefined) => api<T>(path, { method: "POST", body });
export const get = <T,>(path: string) => api<T>(path);

export function useApi<T>(path: string | null, config?: SWRConfiguration<T, ApiError>) {
  return useSWR<T, ApiError>(path, get, { shouldRetryOnError: false, revalidateOnFocus: true, ...config });
}

export const refresh = (prefix: string) => mutate((key) => typeof key === "string" && key.startsWith(prefix));

export const errorText = (e: unknown): string => (e instanceof Error ? e.message : "Something went wrong. Try again.");
