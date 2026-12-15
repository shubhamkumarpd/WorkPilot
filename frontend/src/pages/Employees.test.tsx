import { cleanup, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test } from "vitest";
import { cleanState, loggedInRoutes, mockApi, renderApp } from "../test-utils";

beforeEach(cleanState);
afterEach(() => {
  cleanup();
  cleanState();
});

const emp = (i: number) => ({
  id: i, employee_id: `EMP-${String(i).padStart(4, "0")}`, first_name: `Name${i}`, last_name: "Kumar",
  work_email: `n${i}@example.com`, department_name: i === 1 ? "Engineering" : null, designation_title: null, status: "ACTIVE",
});
const page = (n: number, count = n) => ({ count, results: Array.from({ length: n }, (_, i) => emp(i + 1)) });
const staff = () => ({ ...loggedInRoutes("HR"), "GET /api/attendance/today/": { record: null } });

test("lists employees", async () => {
  mockApi({ ...staff(), "GET /api/employees/": page(2) });
  renderApp("/employees");
  const table = await screen.findByRole("table");
  expect(within(table).getByText("Name1 Kumar")).toBeTruthy();
  expect(within(table).getByText("Engineering")).toBeTruthy();
  expect(within(table).getAllByText("-").length).toBeGreaterThan(0);  // empty department / designation
  expect(screen.queryByRole("button", { name: "Next" })).toBeNull();   // single page
});

test("search sends the text and goes back to page 1", async () => {
  const calls = mockApi({ ...staff(), "GET /api/employees/": page(1) });
  renderApp("/employees");
  await screen.findByRole("table");
  fireEvent.change(screen.getByLabelText("Search employees"), { target: { value: "  asha " } });
  fireEvent.click(screen.getByRole("button", { name: "Search" }));
  await screen.findByRole("table");
  const last = calls.filter((c) => c.url.startsWith("/api/employees/")).at(-1)!;
  expect(last.url).toBe("/api/employees/?page=1&search=asha");
});

test("next and previous page", async () => {
  const calls = mockApi({ ...staff(), "GET /api/employees/": page(25, 60) });
  renderApp("/employees");
  expect(await screen.findByText("Page 1 of 3")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Previous" }).hasAttribute("disabled")).toBe(true);
  fireEvent.click(screen.getByRole("button", { name: "Next" }));
  expect(await screen.findByText("Page 2 of 3")).toBeTruthy();
  expect(calls.filter((c) => c.url.startsWith("/api/employees/")).at(-1)!.url).toBe("/api/employees/?page=2");
  fireEvent.click(screen.getByRole("button", { name: "Next" }));
  expect(await screen.findByText("Page 3 of 3")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Next" }).hasAttribute("disabled")).toBe(true);
});

test("empty result and server error are shown", async () => {
  mockApi({ ...staff(), "GET /api/employees/": page(0) });
  renderApp("/employees");
  expect(await screen.findByText("No employees found.")).toBeTruthy();
  cleanup();
  cleanState();
  mockApi({ ...staff(), "GET /api/employees/": Response.json({ detail: "Something went wrong." }, { status: 500 }) });
  renderApp("/employees");
  expect((await screen.findByRole("alert")).textContent).toBe("Something went wrong.");
});

test("a manager can open the page too", async () => {
  mockApi({ ...loggedInRoutes("MANAGER"), "GET /api/attendance/today/": { record: null }, "GET /api/employees/": page(1) });
  renderApp("/employees");
  expect(await screen.findByRole("table")).toBeTruthy();
});
