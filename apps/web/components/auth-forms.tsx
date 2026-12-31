"use client";
import { Alert, Button, buttonClass, TextField } from "@dealerdefense/shared-ui";
import type { Me } from "@dealerdefense/shared-types";
import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { mutate } from "swr";
import { ApiError, errorText, post, setCsrf } from "@/lib/api";
import { formValues, useConfig } from "@/lib/hooks";
import { ErrorNote } from "./common";

function useForm(send: (v: Record<string, string>) => Promise<void>) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const onSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    setBusy(true);
    setError(null);
    try { await send(v); } catch (err) { setError(err); } finally { setBusy(false); }
  };
  return { busy, error, onSubmit };
}

const Title = ({ children, intro }: { children: string; intro?: ReactNode }) => <><h1 className="text-3xl">{children}</h1>{intro && <p className="mt-1 text-muted">{intro}</p>}</>;
const emailField = <TextField label="Email" name="email" type="email" autoComplete="email" required />;
const passwordHint = "At least 12 characters. A few unrelated words work well.";

/** Only same-site paths, so a crafted link cannot send someone elsewhere after signing in. */
export const safeNext = (v: string | null): string => (v && /^\/(?![/\\])/.test(v) ? v : "/dashboard");

export function LoginForm() {
  const [unverified, setUnverified] = useState<string | null>(null);
  const [resent, setResent] = useState(false);
  const f = useForm(async (v) => {
    setUnverified(null);
    try {
      const me = await post<Me>("/auth/login", { email: v.email, password: v.password });
      setCsrf(me.csrf_token);
      await mutate("/auth/me", me, { revalidate: false });
      window.location.assign(safeNext(new URLSearchParams(window.location.search).get("next")));
    } catch (e) {
      if (e instanceof ApiError && e.details.reason === "email_unverified") { setUnverified(v.email ?? ""); return; }
      throw e;
    }
  });
  return (
    <>
      <Title>Sign in</Title>
      <form onSubmit={f.onSubmit} className="mt-6 space-y-4">
        {emailField}
        <TextField label="Password" name="password" type="password" autoComplete="current-password" required />
        {f.error ? <ErrorNote error={errorText(f.error)} /> : null}
        {unverified !== null && <Alert tone="warn" live action={resent ? "Sent. Check your inbox." : <Button variant="secondary" onClick={async () => { await post("/auth/resend-verification", { email: unverified }); setResent(true); }}>Send the link again</Button>}>Confirm your email address first. The link is in your inbox.</Alert>}
        <Button type="submit" busy={f.busy} className="w-full">Sign in</Button>
      </form>
      <p className="mt-6 flex flex-wrap justify-between gap-3"><Link className="link" href="/forgot">Forgot your password?</Link><Link className="link" href="/register">Create an account</Link></p>
    </>
  );
}

export function RegisterForm() {
  const [done, setDone] = useState<string | null>(null);
  const config = useConfig();
  const f = useForm(async (v) => {
    const r = await post<{ message: string }>("/auth/register", { email: v.email, password: v.password, full_name: v.full_name || null });
    setDone(r.message);
  });
  if (done) return <><Title intro={done}>Almost there</Title><div className="mt-6 space-y-4">{config && !config.email && <Alert tone="warn">Email is not set up on this server, so the link is printed in the server log.</Alert>}<Link href="/login" className={buttonClass("secondary")}>Go to sign in</Link></div></>;
  return (
    <>
      <Title intro="Free to start. No payment card and no credit details.">Create your account</Title>
      <form onSubmit={f.onSubmit} className="mt-6 space-y-4">
        <TextField label="Name (optional)" name="full_name" autoComplete="name" maxLength={120} hint="Used to sign messages to dealerships." />
        {emailField}
        <TextField label="Password" name="password" type="password" autoComplete="new-password" minLength={12} required hint={passwordHint} />
        {f.error ? <ErrorNote error={errorText(f.error)} /> : null}
        <Button type="submit" busy={f.busy} className="w-full">Create account</Button>
        <p className="text-sm text-muted">By creating an account you agree to the <Link className="link" href="/terms">terms</Link> and <Link className="link" href="/privacy">privacy policy</Link>.</p>
      </form>
      <p className="mt-6">Have an account? <Link className="link" href="/login">Sign in</Link></p>
    </>
  );
}

export function ForgotForm() {
  const [done, setDone] = useState<string | null>(null);
  const f = useForm(async (v) => setDone((await post<{ message: string }>("/auth/forgot", { email: v.email })).message));
  return (
    <>
      <Title intro="We will email you a link that works for one hour.">Reset your password</Title>
      {done ? <div className="mt-6"><Alert tone="good" live>{done}</Alert></div> : (
        <form onSubmit={f.onSubmit} className="mt-6 space-y-4">{emailField}{f.error ? <ErrorNote error={errorText(f.error)} /> : null}<Button type="submit" busy={f.busy} className="w-full">Email me a link</Button></form>
      )}
      <p className="mt-6"><Link className="link" href="/login">Back to sign in</Link></p>
    </>
  );
}

/** The token sits after the # so it never reaches a server log. It is removed from the address bar at once. */
const takeToken = (): string => {
  const t = window.location.hash.slice(1);
  if (t) window.history.replaceState(null, "", window.location.pathname);
  return t;
};

export function ResetForm() {
  const token = useRef("");
  const [done, setDone] = useState(false);
  useEffect(() => { token.current = takeToken() || token.current; }, []);
  const f = useForm(async (v) => { await post("/auth/reset", { token: token.current || "missing-token", password: v.password }); setDone(true); });
  if (done) return <><Title intro="All devices are signed out.">Password changed</Title><p className="mt-6"><Link href="/login" className={buttonClass()}>Sign in</Link></p></>;
  return (
    <>
      <Title>Choose a new password</Title>
      <form onSubmit={f.onSubmit} className="mt-6 space-y-4">
        <TextField label="New password" name="password" type="password" autoComplete="new-password" minLength={12} required hint={passwordHint} />
        {f.error ? <ErrorNote error={errorText(f.error)} /> : null}
        <Button type="submit" busy={f.busy} className="w-full">Save password</Button>
      </form>
      <p className="mt-6"><Link className="link" href="/forgot">Ask for a new link</Link></p>
    </>
  );
}

export function VerifyPanel() {
  const token = useRef("");
  const [state, setState] = useState<"ready" | "busy" | "done">("ready");
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { token.current = takeToken() || token.current; }, []);
  // A click, not page load: mail scanners that open links must not use up the token.
  const confirm = async () => {
    setState("busy");
    setError(null);
    try { await post("/auth/verify", { token: token.current || "missing-token" }); setState("done"); } catch (e) { setError(errorText(e)); setState("ready"); }
  };
  if (state === "done") return <><Title intro="You can sign in now.">Email confirmed</Title><p className="mt-6"><Link href="/login" className={buttonClass()}>Sign in</Link></p></>;
  return <><Title intro="One click to finish setting up your account.">Confirm your email</Title><div className="mt-6 space-y-4"><ErrorNote error={error} /><Button busy={state === "busy"} onClick={confirm}>Confirm email</Button></div></>;
}
