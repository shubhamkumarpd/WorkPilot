export type User = { username: string; role: string };

// Access token lives only in memory. Refresh token is kept in sessionStorage
// (cleared when the tab closes) so a page reload does not log the user out.
const KEY = "refresh";
let access = "";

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

function post(url: string, body: object) {
  return fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

async function loadMe(): Promise<User> {
  const res = await fetch("/api/auth/me/", { headers: { Authorization: `Bearer ${access}` } });
  if (!res.ok) throw new Error("Could not load profile");
  return res.json();
}

export async function login(username: string, password: string): Promise<User> {
  const res = await post("/api/auth/login/", { username, password });
  if (res.status === 401) throw new Error("Wrong username or password");
  if (res.status === 429) throw new Error("Too many attempts, wait a minute");
  if (!res.ok) throw new Error("Login failed, try again later");
  const tokens = await res.json();
  access = tokens.access;
  setRefresh(tokens.refresh);
  return loadMe();
}

/** Try to restore the session after a page reload. Returns null if not logged in. */
export async function restoreSession(): Promise<User | null> {
  const refresh = getRefresh();
  if (!refresh) return null;
  try {
    const res = await post("/api/auth/refresh/", { refresh });
    if (!res.ok) {
      if (res.status === 401) setRefresh("");
      return null;
    }
    const tokens = await res.json();
    access = tokens.access;
    setRefresh(tokens.refresh);
    return await loadMe();
  } catch {
    return null;
  }
}

export async function logout(): Promise<void> {
  const refresh = getRefresh();
  access = "";
  setRefresh("");
  if (refresh) {
    try {
      await post("/api/auth/logout/", { refresh });
    } catch {
      /* already logged out locally */
    }
  }
}
