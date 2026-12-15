import { ReactElement } from "react";
import { Navigate, NavLink, Outlet, Route, Routes } from "react-router-dom";
import { Role } from "./api";
import { useAuth } from "./auth";
import { fullName } from "./format";
import Dashboard from "./pages/Dashboard";
import Employees from "./pages/Employees";
import Login from "./pages/Login";

const ALL: Role[] = ["ADMIN", "HR", "MANAGER", "EMPLOYEE"];
const STAFF: Role[] = ["ADMIN", "HR", "MANAGER"];

// One place that decides who sees which page (the server still checks every request).
export const PAGES = [
  { to: "/", label: "Dashboard", roles: ALL, end: true },
  { to: "/employees", label: "Employees", roles: STAFF, end: false },
];

function RequireAuth() {
  const { user, loading } = useAuth();
  if (loading) return <main className="center">Loading...</main>;
  if (!user) return <Navigate to="/login" replace />;
  return <Layout />;
}

function RequireRole({ roles, children }: { roles: Role[]; children: ReactElement }) {
  const { user } = useAuth();
  return user && roles.includes(user.role) ? children : <Navigate to="/" replace />;
}

function Layout() {
  const { user, signOut } = useAuth();
  if (!user) return null;
  return (
    <div className="app">
      <header className="topbar">
        <strong>WorkPilot</strong>
        <nav aria-label="Main">
          {PAGES.filter((p) => p.roles.includes(user.role)).map((p) => (
            <NavLink key={p.to} to={p.to} end={p.end}>
              {p.label}
            </NavLink>
          ))}
        </nav>
        <span className="who">
          {fullName(user)} ({user.role})
        </span>
        <button onClick={signOut}>Log out</button>
      </header>
      <main className="content">
        <Outlet />
      </main>
    </div>
  );
}

function LoginRoute() {
  const { user, loading } = useAuth();
  if (loading) return <main className="center">Loading...</main>;
  return user ? <Navigate to="/" replace /> : <Login />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginRoute />} />
      <Route element={<RequireAuth />}>
        <Route index element={<Dashboard />} />
        <Route path="employees" element={<RequireRole roles={STAFF}><Employees /></RequireRole>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
