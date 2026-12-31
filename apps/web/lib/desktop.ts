"use client";
import { useSyncExternalStore } from "react";

/** What the desktop app's preload script exposes. Absent in a browser. Native notifications are raised by the app itself. */
export interface DesktopBridge { version: string; platform: string; openSettings(): Promise<void> }
declare global {
  interface Window { dealerdefense?: DesktopBridge }
}
const never = () => () => undefined;
export const useDesktop = (): DesktopBridge | undefined => useSyncExternalStore(never, () => window.dealerdefense, () => undefined);
