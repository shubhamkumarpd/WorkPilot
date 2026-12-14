import { useEffect, useState } from "react";
import { api, apiPost } from "../api";
import { formatMinutes, formatTime } from "../format";

type Record = { check_in: string; check_out: string | null; worked_minutes: number | null };

export default function AttendanceCard() {
  const [record, setRecord] = useState<Record | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api<{ record: Record | null }>("/api/attendance/today/")
      .then((d) => active && setRecord(d.record))
      .catch((e: Error) => active && setError(e.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, []);

  async function act(path: string) {
    setBusy(true);
    setError("");
    try {
      setRecord(await apiPost<Record>(path));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card" aria-labelledby="att-title">
      <h2 id="att-title">Today's attendance</h2>
      {loading ? (
        <p>Loading...</p>
      ) : (
        <>
          {!record && <p>You have not checked in today.</p>}
          {record && <p>Checked in at {formatTime(record.check_in)}</p>}
          {record?.check_out && (
            <p>
              Checked out at {formatTime(record.check_out)} - worked {formatMinutes(record.worked_minutes ?? 0)}
            </p>
          )}
          {!record && (
            <button disabled={busy} onClick={() => act("/api/attendance/check-in/")}>
              Check in
            </button>
          )}
          {record && !record.check_out && (
            <button disabled={busy} onClick={() => act("/api/attendance/check-out/")}>
              Check out
            </button>
          )}
        </>
      )}
      {error && <p role="alert" className="error">{error}</p>}
    </section>
  );
}
