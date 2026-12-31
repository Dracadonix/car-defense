/** Security decisions of the desktop shell, kept free of Electron so they can be tested directly. */

export interface Settings { server: string | null; notifications: boolean; theme: "dark" | "light" | "system"; bounds: { width: number; height: number } }
export const DEFAULTS: Settings = { server: null, notifications: true, theme: "dark", bounds: { width: 1320, height: 860 } };

const LOCAL = new Set(["localhost", "127.0.0.1", "[::1]"]);

/** The server's origin, or an error to show. Plain http is allowed only for this computer. */
export function serverOrigin(input: string): { origin: string } | { error: string } {
  const text = input.trim();
  let url: URL;
  try {
    url = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(text) ? text : `https://${text}`);
  } catch {
    return { error: "Enter an address such as https://dealerdefense.example.com" };
  }
  if (url.username || url.password) return { error: "The address must not contain a user name or password" };
  if (url.protocol === "https:" || (url.protocol === "http:" && LOCAL.has(url.hostname))) return { origin: url.origin };
  return { error: "The address must start with https://, so your sign-in stays private" };
}

/** Pages may move only within the chosen server. */
export function sameOrigin(server: string | null, target: string): boolean {
  try {
    return server !== null && new URL(target).origin === server;
  } catch {
    return false;
  }
}

/** Links leaving the app open in the normal browser, and only over the web or email. */
export function externalUrl(target: string): string | null {
  try {
    const url = new URL(target);
    return url.protocol === "https:" || url.protocol === "mailto:" ? url.href : null;
  } catch {
    return null;
  }
}

/** A notification may open only a path on the chosen server. */
export function linkOnServer(server: string, link: string | null): string {
  if (!link || !/^\/(?![/\\])/.test(link)) return `${server}/dashboard`;
  const url = new URL(link, server);
  return url.origin === server ? url.href : `${server}/dashboard`;
}

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const size = (v: unknown, min: number, fallback: number) => (typeof v === "number" && Number.isFinite(v) && v >= min && v <= 10_000 ? Math.round(v) : fallback);

/** Reads saved settings defensively. Anything damaged falls back to its default. */
export function parseSettings(raw: unknown): Settings {
  const o = isObject(raw) ? raw : {};
  const server = typeof o.server === "string" ? serverOrigin(o.server) : { error: "" };
  const bounds = isObject(o.bounds) ? o.bounds : {};
  return {
    server: "origin" in server ? server.origin : null,
    notifications: typeof o.notifications === "boolean" ? o.notifications : DEFAULTS.notifications,
    theme: o.theme === "light" || o.theme === "system" || o.theme === "dark" ? o.theme : DEFAULTS.theme,
    bounds: { width: size(bounds.width, 480, DEFAULTS.bounds.width), height: size(bounds.height, 480, DEFAULTS.bounds.height) },
  };
}

export interface Note { id: string; title: string; body: string; link: string | null; read_at: string | null; created_at: string }

/** Unread items newer than the last check, oldest first. The first check only sets the starting point. */
export function newNotes(notes: Note[], since: string | null): { show: Note[]; since: string } {
  const latest = notes.reduce((a, n) => (n.created_at > a ? n.created_at : a), since ?? "");
  const show = since === null ? [] : notes.filter((n) => !n.read_at && n.created_at > since).sort((a, b) => a.created_at.localeCompare(b.created_at));
  return { show: show.slice(-5), since: latest };
}
