export type Role = "ADMIN" | "HR" | "MANAGER" | "EMPLOYEE";
export type User = { id: number; username: string; first_name: string; last_name: string; role: Role };

// Access token lives only in memory. Refresh token is kept in sessionStorage
// (cleared when the tab closes) so a page reload does not log the user out.
const KEY = "refresh";
let access = "";
let refreshing: Promise<Renewal> | null = null;
let onSessionEnd: (() => void) | null = null;

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

/** Called when the session can no longer be renewed (so the app can show the login page). */
export function setSessionEndHandler(fn: (() => void) | null) {
  onSessionEnd = fn;
}

/** For tests only. */
export function resetApiState() {
  access = "";
  refreshing = null;
  onSessionEnd = null;
}

function getRefresh(): string {
  try {
    return sessionStorage.getItem(KEY) ?? "";
  } catch {
    return "";
  }
}

function setRefresh(token: string) {
  try {
    if (token) sessionStorage.setItem(KEY, token);
    else sessionStorage.removeItem(KEY);
  } catch {
    /* storage blocked: user simply has to log in again after reload */
  }
}

function clearSession() {
  access = "";
  setRefresh("");
}

/** Turns the different error shapes of the API into one readable sentence. */
export function messageFrom(data: unknown): string {
  if (typeof data === "string") return data;
  if (Array.isArray(data)) return data.map(messageFrom).filter(Boolean).join(" ");
  if (data && typeof data === "object") {
    const obj = data as Record<string, unknown>;
    if (typeof obj.detail === "string") return obj.detail;
    return Object.entries(obj)
      .map(([field, value]) => {
        const text = messageFrom(value);
        return field === "non_field_errors" ? text : `${field.replace(/_/g, " ")}: ${text}`;
      })
      .filter(Boolean)
      .join(" ");
  }
  return "";
}

function post(url: string, body: object) {
  return fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

function send(path: string, init: RequestInit) {
  const headers = new Headers(init.headers);
  if (access) headers.set("Authorization", `Bearer ${access}`);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  return fetch(path, { ...init, headers });
}

type Renewal = "ok" | "rejected" | "offline";

async function refreshTokens(): Promise<Renewal> {
  const refresh = getRefresh();
  if (!refresh) return "rejected";
  try {
    const res = await post("/api/auth/refresh/", { refresh });
    if (!res.ok) {
      if (res.status === 401) clearSession();
      return res.status === 401 ? "rejected" : "offline"; // a server hiccup is not a logout
    }
    const tokens = await res.json();
    access = tokens.access;
    setRefresh(tokens.refresh);
    return "ok";
  } catch {
    return "offline"; // network problem: keep the stored token and try again later
  }
}

/** Calls the API with the login token. On 401 it renews the token once (shared by parallel calls) and retries. */
export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res = await send(path, init);
  if (res.status === 401 && getRefresh()) {
    refreshing ??= refreshTokens().finally(() => {
      refreshing = null;
    });
    const outcome = await refreshing;
    if (outcome === "ok") res = await send(path, init);
    else if (outcome === "offline") throw new ApiError("Cannot reach the server. Check your connection and try again.", 0);
  }
  if (res.status === 401) {
    clearSession();
    onSessionEnd?.();
    throw new ApiError("Session expired, please log in again", 401);
  }
  if (!res.ok) {
    let data: unknown;
    try {
      data = await res.json();
    } catch {
      /* no body */
    }
    throw new ApiError(messageFrom(data) || `Request failed (${res.status})`, res.status);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

export const apiPost = <T>(path: string, body?: object) =>
  api<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export async function login(username: string, password: string): Promise<User> {
  const res = await post("/api/auth/login/", { username, password });
  if (res.status === 401) throw new Error("Wrong username or password");
  if (res.status === 429) throw new Error("Too many attempts, wait a minute");
  if (!res.ok) throw new Error("Login failed, try again later");
  const tokens = await res.json();
  access = tokens.access;
  setRefresh(tokens.refresh);
  return api<User>("/api/auth/me/");
}

/** Try to restore the session after a page reload. Returns null if not logged in. */
export async function restoreSession(): Promise<User | null> {
  if ((await refreshTokens()) !== "ok") return null;
  try {
    return await api<User>("/api/auth/me/");
  } catch {
    return null;
  }
}

export async function logout(): Promise<void> {
  const refresh = getRefresh();
  clearSession();
  if (refresh) {
    try {
      await post("/api/auth/logout/", { refresh });
    } catch {
      /* already logged out locally */
    }
  }
}
