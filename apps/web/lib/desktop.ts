"use client";
import { useSyncExternalStore } from "react";

/** What the desktop app's preload script exposes. Absent in a browser. */
export interface DesktopBridge {
  version: string;
  platform: string;
  notify(note: { id: string; title: string; body: string; link: string | null }): Promise<boolean>;
  setBadge(count: number): Promise<void>;
  openSettings(): Promise<void>;
}
declare global {
  interface Window { dealerdefense?: DesktopBridge }
}
const never = () => () => undefined;
export const useDesktop = (): DesktopBridge | undefined => useSyncExternalStore(never, () => window.dealerdefense, () => undefined);
