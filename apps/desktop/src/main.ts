import { app, BrowserWindow, ipcMain, Menu, net, Notification, protocol, session, shell, type IpcMainInvokeEvent, type MenuItemConstructorOptions, type WebContents } from "electron";
import { readFileSync, renameSync, writeFileSync } from "node:fs";
import { join, normalize, sep } from "node:path";
import { pathToFileURL } from "node:url";
import { externalUrl, linkOnServer, newNotes, parseSettings, sameOrigin, serverOrigin, type Note, type Settings } from "./policy";

const SETUP = "app://setup";
const RENDERER = join(__dirname, "renderer");
const POLL_MS = Number(process.env.DD_POLL_MS) || 30_000;

protocol.registerSchemesAsPrivileged([{ scheme: "app", privileges: { standard: true, secure: true } }]);
if (process.env.DD_USER_DATA && !app.isPackaged) app.setPath("userData", process.env.DD_USER_DATA);
app.setAppUserModelId("com.dealerdefense.desktop");

let win: BrowserWindow | null = null;
let settings: Settings;
let since: string | null = null;
let timer: NodeJS.Timeout | undefined;

const file = () => join(app.getPath("userData"), "settings.json");

function load(): Settings {
  try {
    return parseSettings(JSON.parse(readFileSync(file(), "utf8")));
  } catch {
    return parseSettings(null);
  }
}

/** Holds no secrets. The sign-in cookie lives in Chromium's store, encrypted with the operating system's key. */
function save(patch: Partial<Settings>): void {
  settings = parseSettings({ ...settings, ...patch });
  const tmp = `${file()}.tmp`;
  writeFileSync(tmp, JSON.stringify(settings, null, 2), { mode: 0o600 });
  renameSync(tmp, file());
}

function openExternal(target: string): void {
  const url = externalUrl(target);
  if (url) void shell.openExternal(url);
}

function guard(contents: WebContents): void {
  const check = (e: { preventDefault: () => void }, url: string) => {
    if (sameOrigin(settings.server, url) || url.startsWith(`${SETUP}/`)) return;
    e.preventDefault();
    openExternal(url);
  };
  contents.on("will-navigate", (e) => check(e, e.url));
  contents.on("will-redirect", (e) => { if (e.isMainFrame) check(e, e.url); });
  contents.on("will-attach-webview", (e) => e.preventDefault());
  contents.setWindowOpenHandler(({ url }) => {
    if (sameOrigin(settings.server, url)) void contents.loadURL(url); else openExternal(url);
    return { action: "deny" };
  });
}

function createWindow(kind: "app" | "setup"): BrowserWindow {
  const next = new BrowserWindow({
    ...settings.bounds, minWidth: 480, minHeight: 480, show: false, backgroundColor: "#0f1113", title: "DealerDefense",
    webPreferences: {
      preload: join(__dirname, kind === "app" ? "preload.cjs" : "preload-setup.cjs"), additionalArguments: [`--dd-version=${app.getVersion()}`],
      contextIsolation: true, nodeIntegration: false, sandbox: true, webSecurity: true, spellcheck: true,
    },
  });
  next.once("ready-to-show", () => next.show());
  next.on("close", () => { if (!next.isMaximized() && !next.isFullScreen()) save({ bounds: { width: next.getBounds().width, height: next.getBounds().height } }); });
  next.on("closed", () => { if (win === next) win = null; });
  return next;
}

/** Each kind of page gets its own window and preload script, so the web app never sees the setup bridge. */
function show(kind: "app" | "setup", url: string): void {
  const old = win;
  win = createWindow(kind);
  if (kind === "app") {
    win.webContents.on("did-fail-load", (_e, code, _text, failed, isMain) => { if (isMain && code !== -3 && sameOrigin(settings.server, failed)) show("setup", `${SETUP}/index.html?offline=1`); });
  }
  void win.loadURL(url).catch(() => undefined);
  if (old) setImmediate(() => old.destroy());
}

const openApp = (link: string | null = "/dashboard") => (settings.server ? show("app", linkOnServer(settings.server, link)) : openSettings());
const openSettings = () => show("setup", `${SETUP}/index.html`);

function focus(): void {
  if (!win) openApp();
  if (win?.isMinimized()) win.restore();
  win?.focus();
}

async function poll(): Promise<void> {
  if (!settings.server || !settings.notifications) return;
  try {
    const me = await session.defaultSession.fetch(`${settings.server}/api/auth/me`, { credentials: "include" });
    if (!me.ok) { since = null; app.setBadgeCount(0); return; }
    const wanted = ((await me.json()) as { user: { preferences: { desktop_notifications?: boolean } } }).user.preferences.desktop_notifications !== false;
    const res = await session.defaultSession.fetch(`${settings.server}/api/notifications`, { credentials: "include" });
    if (!res.ok) return;
    const notes = (await res.json()) as Note[];
    app.setBadgeCount(notes.filter((n) => !n.read_at).length);
    const fresh = newNotes(notes, since);
    since = fresh.since;
    if (!wanted) return;
    for (const n of fresh.show) {
      app.emit("dd-notified", n.title); // Seen by the end-to-end test, which has no desktop to show on.
      if (!Notification.isSupported()) continue;
      const note = new Notification({ title: n.title, body: n.body });
      note.on("click", () => { if (!settings.server) return; const url = linkOnServer(settings.server, n.link); focus(); void win?.loadURL(url); });
      note.show();
    }
  } catch {
    // Offline or restarting. The next poll tries again.
  }
}

/** Setup calls are answered only for our own bundled page. */
function handleSetup<T>(channel: string, fn: (arg: unknown) => T | Promise<T>): void {
  ipcMain.handle(channel, (e: IpcMainInvokeEvent, arg: unknown) => {
    if (!e.senderFrame?.url.startsWith(`${SETUP}/`)) throw new Error("Not allowed");
    return fn(arg);
  });
}

function registerIpc(): void {
  handleSetup("setup:load", () => ({ settings, version: app.getVersion() }));
  handleSetup("setup:back", () => openApp());
  handleSetup("setup:update", (arg) => { const patch = (arg ?? {}) as Partial<Settings>; save({ notifications: patch.notifications ?? settings.notifications, theme: patch.theme ?? settings.theme }); return settings; });
  handleSetup("setup:connect", async (address) => {
    const parsed = serverOrigin(typeof address === "string" ? address : "");
    if ("error" in parsed) return parsed.error;
    try {
      const res = await net.fetch(`${parsed.origin}/api/health/live`, { signal: AbortSignal.timeout(10_000), credentials: "omit" });
      if (!res.ok || ((await res.json()) as { status?: string }).status !== "ok") return "That address answered, but it is not a DealerDefense server";
    } catch {
      return "That server could not be reached. Check the address and your connection.";
    }
    save({ server: parsed.origin });
    since = null;
    setImmediate(() => openApp());
    return null;
  });
  ipcMain.handle("app:settings", (e) => { if (sameOrigin(settings.server, e.senderFrame?.url ?? "")) setImmediate(openSettings); });
}

function menu(): void {
  const mac = process.platform === "darwin";
  const prefs: MenuItemConstructorOptions = { label: "Settings", accelerator: "CmdOrCtrl+,", click: openSettings };
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    ...(mac ? [{ label: app.name, submenu: [{ role: "about" as const }, prefs, { type: "separator" as const }, { role: "hide" as const }, { role: "quit" as const }] }] : []),
    { label: "File", submenu: [{ label: "Dashboard", accelerator: "CmdOrCtrl+D", click: () => openApp() }, { label: "Negotiations", accelerator: "CmdOrCtrl+N", click: () => openApp("/negotiations") }, ...(mac ? [] : [prefs, { role: "quit" as const }])] },
    { role: "editMenu" },
    { label: "View", submenu: [{ role: "reload" }, { role: "resetZoom" }, { role: "zoomIn" }, { role: "zoomOut" }, { role: "togglefullscreen" }] },
    { role: "windowMenu" },
  ]));
}

function serveSetup(): void {
  protocol.handle("app", async (req) => {
    const url = new URL(req.url);
    const path = normalize(join(RENDERER, decodeURIComponent(url.pathname)));
    if (url.host !== "setup" || !path.startsWith(RENDERER + sep)) return new Response("Not found", { status: 404 });
    const res = await net.fetch(pathToFileURL(path).href).catch(() => new Response("Not found", { status: 404 }));
    const headers = new Headers(res.headers);
    headers.set("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:; base-uri 'none'; form-action 'none'");
    return new Response(res.body, { status: res.status, headers });
  });
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", focus);
  app.on("web-contents-created", (_e, contents) => guard(contents));
  void app.whenReady().then(() => {
    settings = load();
    session.defaultSession.setPermissionRequestHandler((_c, permission, done) => done(permission === "clipboard-sanitized-write"));
    session.defaultSession.setPermissionCheckHandler((_c, permission) => permission === "clipboard-sanitized-write");
    serveSetup();
    registerIpc();
    menu();
    openApp();
    timer = setInterval(() => void poll(), POLL_MS);
    app.on("activate", focus);
  });
  app.on("window-all-closed", () => { if (process.platform !== "darwin") app.quit(); });
  app.on("quit", () => clearInterval(timer));
}
