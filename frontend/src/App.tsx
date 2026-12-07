import { FormEvent, useEffect, useState } from "react";
import { login, logout, restoreSession, User } from "./api";

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    restoreSession().then((u) => {
      setUser(u);
      setLoading(false);
    });
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      setUser(await login(String(form.get("username")), String(form.get("password"))));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const style = { maxWidth: 320, margin: "48px auto", padding: 16, fontFamily: "system-ui" };

  if (loading) return <main style={style}>Loading...</main>;

  if (user) {
    return (
      <main style={style}>
        <h1>WorkPilot</h1>
        <p>Welcome, {user.username} ({user.role})</p>
        <button onClick={async () => { await logout(); setUser(null); }}>Log out</button>
      </main>
    );
  }
  return (
    <main style={style}>
      <h1>WorkPilot</h1>
      <form onSubmit={submit} style={{ display: "grid", gap: 12 }}>
        <label>Username <input name="username" required autoComplete="username" /></label>
        <label>Password <input name="password" type="password" required autoComplete="current-password" /></label>
        <button disabled={busy}>Log in</button>
        {error && <p role="alert">{error}</p>}
      </form>
    </main>
  );
}
