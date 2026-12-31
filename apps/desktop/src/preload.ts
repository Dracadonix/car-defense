import { contextBridge, ipcRenderer } from "electron";

// The web app gets the smallest possible bridge: who it is running in, and a way to open settings.
contextBridge.exposeInMainWorld("dealerdefense", {
  version: process.argv.find((a) => a.startsWith("--dd-version="))?.slice(13) ?? "",
  platform: process.platform,
  openSettings: () => ipcRenderer.invoke("app:settings"),
});
