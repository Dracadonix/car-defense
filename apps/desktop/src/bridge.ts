import type { Settings } from "./policy";

export interface SetupState { settings: Settings; version: string }
export interface SetupBridge {
  load(): Promise<SetupState>;
  /** Checks the address, then saves and opens it. Resolves to an error to show, or null. */
  connect(address: string): Promise<string | null>;
  update(patch: { notifications?: boolean; theme?: Settings["theme"] }): Promise<Settings>;
  back(): Promise<void>;
}
