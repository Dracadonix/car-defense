import { contextBridge, ipcRenderer } from "electron";
import type { SetupBridge } from "./bridge";

const bridge: SetupBridge = {
  load: () => ipcRenderer.invoke("setup:load"),
  connect: (address) => ipcRenderer.invoke("setup:connect", address),
  update: (patch) => ipcRenderer.invoke("setup:update", patch),
  back: () => ipcRenderer.invoke("setup:back"),
};
contextBridge.exposeInMainWorld("setup", bridge);
