import { Alert, applyTheme, Button, Checkbox, Panel, SelectField, TextField } from "@dealerdefense/shared-ui";
import { StrictMode, useEffect, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import type { SetupBridge, SetupState } from "../src/bridge";
import type { Settings } from "../src/policy";
import "./setup.css";

declare global {
  interface Window { setup: SetupBridge }
}
const offline = new URLSearchParams(location.search).has("offline");

function Setup() {
  const [state, setState] = useState<SetupState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { void window.setup.load().then((s) => { applyTheme(s.settings.theme); setState(s); }); }, []);
  if (!state) return null;
  const s = state.settings;
  const update = async (patch: Partial<Pick<Settings, "notifications" | "theme">>) => { const settings = await window.setup.update(patch); applyTheme(settings.theme); setState({ ...state, settings }); };
  const connect = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const address = String(new FormData(e.currentTarget).get("address") ?? "");
    setBusy(true);
    setError(await window.setup.connect(address));
    setBusy(false);
  };
  return (
    <main className="mx-auto max-w-xl space-y-6 p-6 py-10">
      <div><h1 className="text-3xl">{s.server ? "Desktop settings" : "Connect to DealerDefense"}</h1>{!s.server && <p className="mt-1 text-muted">Enter the address you use to open DealerDefense in a browser.</p>}</div>
      {offline && <Alert tone="warn" live title="The server could not be reached" action={<Button variant="secondary" onClick={() => window.setup.back()}>Try again</Button>}>Check your connection. Nothing you saved is lost.</Alert>}
      <Panel title="Server">
        <form onSubmit={connect} className="space-y-4">
          <TextField label="Address" name="address" required defaultValue={s.server ?? ""} placeholder="https://dealerdefense.example.com" autoComplete="off" error={error} />
          <Button type="submit" busy={busy}>Connect</Button>
        </form>
      </Panel>
      <Panel title="This computer">
        <div className="space-y-4">
          <Checkbox label="Show desktop notifications" hint="For dealer replies and messages that need your approval" checked={s.notifications} onChange={(e) => update({ notifications: e.target.checked })} />
          <SelectField label="Theme of this window" value={s.theme} onChange={(e) => update({ theme: e.target.value as Settings["theme"] })}><option value="dark">Dark</option><option value="light">Light</option><option value="system">Match my device</option></SelectField>
        </div>
      </Panel>
      <div className="flex items-center justify-between gap-4">{s.server ? <Button variant="secondary" onClick={() => window.setup.back()}>Back to DealerDefense</Button> : <span />}<p className="text-sm text-muted">Version {state.version}</p></div>
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<StrictMode><Setup /></StrictMode>);
