import { FormEvent, useEffect, useState } from "react";
import { api } from "../api";
import { fullName } from "../format";

type Employee = {
  id: number;
  employee_id: string;
  first_name: string;
  last_name: string;
  work_email: string;
  department_name: string | null;
  designation_title: string | null;
  status: string;
};
type Page = { count: number; results: Employee[] };
const PAGE_SIZE = 25;

export default function Employees() {
  const [page, setPage] = useState(1);
  const [query, setQuery] = useState("");
  const [data, setData] = useState<Page | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const params = new URLSearchParams({ page: String(page) });
    if (query) params.set("search", query);
    setLoading(true);
    setError("");
    api<Page>(`/api/employees/?${params}`)
      .then((d) => active && setData(d))
      .catch((e: Error) => active && setError(e.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [page, query]);

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPage(1);
    setQuery(String(new FormData(event.currentTarget).get("q") ?? "").trim());
  }

  const pages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1;

  return (
    <>
      <h1>Employees</h1>
      <form onSubmit={search} role="search" className="row">
        <input name="q" placeholder="Search name, ID or email" aria-label="Search employees" />
        <button>Search</button>
      </form>
      {error && <p role="alert" className="error">{error}</p>}
      {loading && <p>Loading...</p>}
      {!loading && data && data.results.length === 0 && <p>No employees found.</p>}
      {data && data.results.length > 0 && (
        <table>
          <thead>
            <tr><th>ID</th><th>Name</th><th>Email</th><th>Department</th><th>Designation</th><th>Status</th></tr>
          </thead>
          <tbody>
            {data.results.map((e) => (
              <tr key={e.id}>
                <td>{e.employee_id}</td>
                <td>{fullName(e)}</td>
                <td>{e.work_email}</td>
                <td>{e.department_name ?? "-"}</td>
                <td>{e.designation_title ?? "-"}</td>
                <td>{e.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {data && data.count > PAGE_SIZE && (
        <div className="row">
          <button disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
          <span>Page {page} of {pages}</span>
          <button disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button>
        </div>
      )}
    </>
  );
}
