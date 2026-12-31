import { afterEach, describe, expect, it, vi } from "vitest";
import { safeNext } from "@/components/auth-forms";
import { api, ApiError, setCsrf } from "@/lib/api";
import { device } from "@/lib/device";
import { fieldValue } from "@/lib/documents";
import { amount, compact, fraction, int } from "@/lib/hooks";

describe("form values", () => {
  it("keeps exact cents and treats empty as missing", () => {
    expect(amount("$1,250.10")).toBe("1250.10");
    expect(amount("  ")).toBeNull();
    expect(int("60")).toBe(60);
    expect(fraction("6.25")).toBe("0.062500");
    expect(compact({ a: null, b: "", c: 0, d: false })).toEqual({ c: 0, d: false });
  });
});
it("only follows same-site links after signing in", () => {
  expect(safeNext("/negotiations/1?x=2")).toBe("/negotiations/1?x=2");
  for (const bad of ["//evil.com", "/\\evil.com", "https://evil.com", "javascript:alert(1)", null, ""]) expect(safeNext(bad)).toBe("/dashboard");
});
it("does not show a rate or a term as money", () => {
  expect(fieldValue("apr", "9.9")).toBe("9.90%");
  expect(fieldValue("term_months", "72")).toBe("72");
  expect(fieldValue("otd_price", "31000")).toBe("$31,000.00");
});
it("names a device", () => {
  expect(device("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36")).toBe("Chrome on Windows");
  expect(device("")).toBe("Unknown browser");
});
describe("api", () => {
  afterEach(() => vi.unstubAllGlobals());
  const reply = (status: number, body: unknown) => vi.fn<(url: string, init: RequestInit) => Promise<Response>>(async () => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } }));
  it("sends the CSRF token to this origin only", async () => {
    const f = reply(200, { ok: true });
    vi.stubGlobal("fetch", f);
    setCsrf("token-1");
    await api("/x", { body: { a: 1 } });
    expect(f.mock.calls[0]![0]).toBe("/api/x");
    expect(f.mock.calls[0]![1]).toMatchObject({ method: "POST", credentials: "same-origin", headers: { "X-CSRF-Token": "token-1" } });
  });
  it("carries the server's message and code", async () => {
    vi.stubGlobal("fetch", reply(402, { error: { code: "plan_limit", message: "Limit reached", details: { limit: 2 } } }));
    await expect(api("/x")).rejects.toMatchObject({ status: 402, code: "plan_limit", message: "Limit reached", details: { limit: 2 } } satisfies Partial<ApiError>);
  });
  it("explains a lost connection", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("failed"); }));
    await expect(api("/x")).rejects.toMatchObject({ code: "offline" });
  });
});
