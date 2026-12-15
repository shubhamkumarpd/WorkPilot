import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import App from "./App";
import { resetApiState, Role } from "./api";
import { AuthProvider } from "./auth";

export type Call = { method: string; url: string; body: unknown; auth: string | null };
type Handler = (call: Call) => Response | object | undefined;

/** Replaces fetch with fake routes like "GET /api/employees/". Matching ignores the query string. */
export function mockApi(routes: Record<string, Handler | Response | object>) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: string, init: RequestInit = {}) => {
      const method = init.method ?? "GET";
      const headers = new Headers(init.headers);
      const call: Call = {
        method,
        url: input,
        body: init.body ? JSON.parse(String(init.body)) : undefined,
        auth: headers.get("Authorization"),
      };
      calls.push(call);
      const route = routes[`${method} ${input.split("?")[0]}`];
      const result = typeof route === "function" ? route(call) : route;
      if (result === undefined) return new Response("{}", { status: 404 });
      return result instanceof Response ? result : Response.json(result);
    }),
  );
  return calls;
}

export const person = (role: Role) => ({ id: 1, username: "asha", first_name: "Asha", last_name: "Rao", role });

/** A logged-in session: reload restores it from the stored refresh token. */
export function loggedInRoutes(role: Role) {
  sessionStorage.setItem("refresh", "r0");
  return {
    "POST /api/auth/refresh/": { access: "a1", refresh: "r1" },
    "GET /api/auth/me/": person(role),
    "POST /api/auth/logout/": new Response(null, { status: 204 }),
  };
}

export function renderApp(path = "/") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>,
  );
}

export function cleanState() {
  sessionStorage.clear();
  resetApiState();
  vi.unstubAllGlobals();
}
