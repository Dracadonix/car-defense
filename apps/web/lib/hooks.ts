"use client";
import { useCallback, useState } from "react";
import type { AppConfig, Me } from "@dealerdefense/shared-types";
import { errorText, setCsrf, useApi } from "./api";

export function useMe() {
  const r = useApi<Me>("/auth/me", { revalidateOnFocus: true, dedupingInterval: 5000 });
  if (r.data) setCsrf(r.data.csrf_token);
  return r;
}

export const useConfig = () => useApi<AppConfig>("/config", { revalidateOnFocus: false }).data;

/** Runs one user action at a time and keeps its error next to the control that caused it. */
export function useAction() {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const run = useCallback(async <T,>(name: string, fn: () => Promise<T>): Promise<T | undefined> => {
    setBusy(name);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      setError(errorText(e));
      return undefined;
    } finally {
      setBusy(null);
    }
  }, []);
  return { busy, error, run, setError };
}

export type FormValues = Record<string, string>;

export function formValues(form: HTMLFormElement): FormValues {
  const out: FormValues = {};
  new FormData(form).forEach((v, k) => { if (typeof v === "string") out[k] = v.trim(); });
  return out;
}

/** "$1,250.50" to "1250.50"; empty to null. Kept as text, so no cents are lost to floating point. */
export const amount = (v: string | undefined): string | null => {
  const s = (v ?? "").replace(/[$,\s]/g, "");
  return s === "" ? null : s;
};
export const int = (v: string | undefined): number | null => {
  const s = amount(v);
  return s === null ? null : Math.trunc(Number(s));
};
/** "6.25" percent to "0.0625". */
export const fraction = (v: string | undefined): string | null => {
  const s = amount(v);
  return s === null ? null : (Number(s) / 100).toFixed(6);
};
/** Drops empty values, so the server applies its own defaults. */
export function compact<T extends Record<string, unknown>>(o: T): Partial<T> {
  return Object.fromEntries(Object.entries(o).filter(([, v]) => v !== null && v !== undefined && v !== "")) as Partial<T>;
}
