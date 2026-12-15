import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { api, apiPost, login, messageFrom, setSessionEndHandler } from "./api";
import { cleanState, mockApi, person } from "./test-utils";

beforeEach(cleanState);
afterEach(cleanState);

test("messageFrom reads the different error shapes", () => {
  expect(messageFrom({ detail: "Not allowed." })).toBe("Not allowed.");
  expect(messageFrom(["Too many days."])).toBe("Too many days.");
  expect(messageFrom({ end_date: ["Bad date."], non_field_errors: ["Overlap."] })).toBe("end date: Bad date. Overlap.");
  expect(messageFrom(null)).toBe("");
});

test("sends the login token with every call", async () => {
  const calls = mockApi({
    "POST /api/auth/login/": { access: "tok", refresh: "ref" },
    "GET /api/auth/me/": person("HR"),
    "GET /api/things/": { ok: true },
  });
  await login("asha", "x");
  await api("/api/things/");
  expect(calls.at(-1)?.auth).toBe("Bearer tok");
  expect(sessionStorage.getItem("refresh")).toBe("ref");
});

test("renews an expired token once and retries, even for parallel calls", async () => {
  sessionStorage.setItem("refresh", "r0");
  let refreshes = 0;
  const calls = mockApi({
    "POST /api/auth/refresh/": () => {
      refreshes++;
      return { access: "fresh", refresh: "r1" };
    },
    "GET /api/things/": (c) => (c.auth === "Bearer fresh" ? { ok: true } : new Response("{}", { status: 401 })),
  });
  const [a, b] = await Promise.all([api("/api/things/"), api("/api/things/")]);
  expect(a).toEqual({ ok: true });
  expect(b).toEqual({ ok: true });
  expect(refreshes).toBe(1);
  expect(sessionStorage.getItem("refresh")).toBe("r1");
  expect(calls.filter((c) => c.url === "/api/things/")).toHaveLength(4);
});

test("ends the session when the token cannot be renewed", async () => {
  sessionStorage.setItem("refresh", "dead");
  const ended = vi.fn();
  setSessionEndHandler(ended);
  mockApi({ "POST /api/auth/refresh/": new Response("{}", { status: 401 }), "GET /api/things/": new Response("{}", { status: 401 }) });
  await expect(api("/api/things/")).rejects.toMatchObject({ status: 401 });
  expect(ended).toHaveBeenCalledOnce();
  expect(sessionStorage.getItem("refresh")).toBeNull();
});

test("a network problem while renewing keeps the stored token", async () => {
  sessionStorage.setItem("refresh", "keep");
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/api/things/") return new Response("{}", { status: 401 });
    throw new TypeError("network down");
  }));
  const ended = vi.fn();
  setSessionEndHandler(ended);
  await expect(api("/api/things/")).rejects.toThrow("Cannot reach the server");
  expect(sessionStorage.getItem("refresh")).toBe("keep");
  expect(ended).not.toHaveBeenCalled();  // not logged out because of a network blip
});

test("errors carry the server message; 204 has no body", async () => {
  mockApi({
    "POST /api/bad/": Response.json({ detail: "You are on approved leave today." }, { status: 400 }),
    "POST /api/broken/": new Response("<html>", { status: 500 }),
    "POST /api/empty/": new Response(null, { status: 204 }),
  });
  await expect(apiPost("/api/bad/")).rejects.toThrow("You are on approved leave today.");
  await expect(apiPost("/api/broken/")).rejects.toThrow("Request failed (500)");
  await expect(apiPost("/api/empty/")).resolves.toBeUndefined();
});

test("login errors are readable", async () => {
  mockApi({ "POST /api/auth/login/": new Response("{}", { status: 429 }) });
  await expect(login("a", "b")).rejects.toThrow("Too many attempts");
});
