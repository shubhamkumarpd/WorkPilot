export type User = { username: string; role: string };

export async function login(username: string, password: string): Promise<User> {
  const res = await fetch("/api/auth/login/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (res.status === 401) throw new Error("Wrong username or password");
  if (!res.ok) throw new Error("Login failed, try again later");
  const { access } = await res.json();
  const me = await fetch("/api/auth/me/", { headers: { Authorization: `Bearer ${access}` } });
  if (!me.ok) throw new Error("Could not load profile");
  return me.json();
}
