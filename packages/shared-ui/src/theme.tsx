"use client";
import { useSyncExternalStore } from "react";

export type Theme = "dark" | "light" | "system";
const KEY = "dd-theme";
const listeners = new Set<() => void>();

const read = (): Theme => {
  try {
    const v = localStorage.getItem(KEY);
    return v === "light" || v === "system" ? v : "dark";
  } catch {
    return "dark";
  }
};

export function applyTheme(t: Theme): void {
  const light = t === "light" || (t === "system" && matchMedia("(prefers-color-scheme: light)").matches);
  document.documentElement.dataset.theme = light ? "light" : "dark";
}

export function setTheme(t: Theme): void {
  try {
    localStorage.setItem(KEY, t);
  } catch {
    // Private windows can refuse storage. The theme still applies to this page.
  }
  applyTheme(t);
  listeners.forEach((l) => l());
}

export const useTheme = (): Theme => useSyncExternalStore((l) => (listeners.add(l), () => listeners.delete(l)), read, () => "dark");
