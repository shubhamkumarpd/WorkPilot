import { cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test } from "vitest";
import { cleanState, loggedInRoutes, mockApi, person, renderApp } from "./test-utils";

beforeEach(cleanState);
afterEach(() => {
  cleanup();
  cleanState();
});

const noAttendance = { "GET /api/attendance/today/": { record: null } };

async function signIn() {
  fireEvent.change(await screen.findByLabelText("Username"), { target: { value: "asha" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "x" } });
  fireEvent.click(screen.getByRole("button", { name: "Log in" }));
}

test("logged-out visitors are sent to the login page", async () => {
  mockApi({});
  renderApp("/employees");
  expect(await screen.findByRole("button", { name: "Log in" })).toBeTruthy();
});

test("login shows the dashboard with name and role", async () => {
  mockApi({
    "POST /api/auth/login/": { access: "t", refresh: "r" },
    "GET /api/auth/me/": person("HR"),
    ...noAttendance,
  });
  renderApp("/login");
  await signIn();
  expect(await screen.findByText("Hello, Asha Rao")).toBeTruthy();
  expect(screen.getByText("Asha Rao (HR)")).toBeTruthy();
});

test("wrong password shows an error and stays on login", async () => {
  mockApi({ "POST /api/auth/login/": new Response("{}", { status: 401 }) });
  renderApp("/login");
  await signIn();
  expect((await screen.findByRole("alert")).textContent).toBe("Wrong username or password");
  expect(screen.getByRole("button", { name: "Log in" })).toBeTruthy();
});

test("a reload keeps you logged in", async () => {
  mockApi({ ...loggedInRoutes("EMPLOYEE"), ...noAttendance });
  renderApp("/");
  expect(await screen.findByText("Hello, Asha Rao")).toBeTruthy();
  expect(sessionStorage.getItem("refresh")).toBe("r1");
});

test("log out returns to the login page and tells the server", async () => {
  const calls = mockApi({ ...loggedInRoutes("EMPLOYEE"), ...noAttendance });
  renderApp("/");
  fireEvent.click(await screen.findByRole("button", { name: "Log out" }));
  expect(await screen.findByRole("button", { name: "Log in" })).toBeTruthy();
  expect(calls.some((c) => c.url === "/api/auth/logout/")).toBe(true);
  expect(sessionStorage.getItem("refresh")).toBeNull();
});

test("menu depends on the role", async () => {
  mockApi({ ...loggedInRoutes("HR"), ...noAttendance });
  renderApp("/");
  const nav = await screen.findByRole("navigation", { name: "Main" });
  expect(nav.textContent).toContain("Employees");
  cleanup();
  cleanState();
  mockApi({ ...loggedInRoutes("EMPLOYEE"), ...noAttendance });
  renderApp("/");
  const nav2 = await screen.findByRole("navigation", { name: "Main" });
  expect(nav2.textContent).toContain("Dashboard");
  expect(nav2.textContent).not.toContain("Employees");
});

test("an employee who types the employees address lands on the dashboard", async () => {
  const calls = mockApi({ ...loggedInRoutes("EMPLOYEE"), ...noAttendance });
  renderApp("/employees");
  expect(await screen.findByText("Hello, Asha Rao")).toBeTruthy();
  expect(calls.some((c) => c.url.startsWith("/api/employees/"))).toBe(false);
});

test("if the session expires while using the app, the login page appears", async () => {
  mockApi({
    ...loggedInRoutes("HR"),
    "GET /api/attendance/today/": () => new Response("{}", { status: 401 }),
  });
  renderApp("/");
  await screen.findByText("Hello, Asha Rao");
  await waitFor(() => expect(screen.getByRole("button", { name: "Log in" })).toBeTruthy());
});
