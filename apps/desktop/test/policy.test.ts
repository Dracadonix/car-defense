import { describe, expect, it } from "vitest";
import { DEFAULTS, externalUrl, linkOnServer, newNotes, parseSettings, sameOrigin, serverOrigin, type Note } from "../src/policy";

const S = "https://dd.example.com";
describe("server address", () => {
  it.each([["dd.example.com", S], [" https://dd.example.com/dashboard?x=1 ", S], ["http://localhost:3000", "http://localhost:3000"]])("accepts %s", (a, origin) => expect(serverOrigin(a)).toEqual({ origin }));
  it.each(["http://dd.example.com", "file:///etc/passwd", "javascript:alert(1)", "https://user:pw@dd.example.com", "", "http://localhost.evil.com"])("refuses %s", (a) => expect(serverOrigin(a)).toHaveProperty("error"));
});
describe("navigation", () => {
  it("stays on the server", () => {
    expect(sameOrigin(S, `${S}/x`)).toBe(true);
    for (const u of ["https://dd.example.com.evil.com/", "http://dd.example.com/", "file:///x", "nonsense"]) expect(sameOrigin(S, u)).toBe(false);
    expect(sameOrigin(null, `${S}/`)).toBe(false);
  });
  it("opens only web and email links outside", () => {
    expect(externalUrl("https://nhtsa.gov/recalls")).toBe("https://nhtsa.gov/recalls");
    for (const u of ["file:///C:/x.exe", "javascript:1", "smb://host/x", "ms-settings:", "http://plain.example"]) expect(externalUrl(u)).toBeNull();
  });
  it("keeps notification links on the server", () => {
    expect(linkOnServer(S, "/negotiations/1")).toBe(`${S}/negotiations/1`);
    for (const l of ["//evil.com", "/\\evil.com", "https://evil.com", null]) expect(linkOnServer(S, l)).toBe(`${S}/dashboard`);
  });
});
it("recovers from damaged settings", () => {
  expect(parseSettings("x")).toEqual(DEFAULTS);
  expect(parseSettings({ server: "http://evil.com", notifications: "yes", theme: "pink", bounds: { width: -5, height: 1e9 } })).toEqual(DEFAULTS);
});
it("announces only new unread items", () => {
  const n = (id: string, at: string, read: string | null = null): Note => ({ id, title: id, body: "", link: null, read_at: read, created_at: at });
  const first = newNotes([n("a", "2026-01-01")], null);
  expect(first).toEqual({ show: [], since: "2026-01-01" });
  expect(newNotes([n("c", "2026-01-03"), n("b", "2026-01-02"), n("r", "2026-01-04", "x"), n("a", "2026-01-01")], first.since).show.map((x) => x.id)).toEqual(["b", "c"]);
});
