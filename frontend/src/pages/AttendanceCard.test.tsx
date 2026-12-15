import { cleanup, fireEvent, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test } from "vitest";
import { cleanState, loggedInRoutes, mockApi, renderApp } from "../test-utils";

beforeEach(cleanState);
afterEach(() => {
  cleanup();
  cleanState();
});

const IN = "2026-03-04T03:35:00Z";

test("check in, then check out", async () => {
  const calls = mockApi({
    ...loggedInRoutes("EMPLOYEE"),
    "GET /api/attendance/today/": { record: null },
    "POST /api/attendance/check-in/": { check_in: IN, check_out: null, worked_minutes: null },
    "POST /api/attendance/check-out/": { check_in: IN, check_out: "2026-03-04T12:05:00Z", worked_minutes: 510 },
  });
  renderApp("/");
  expect(await screen.findByText("You have not checked in today.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Check in" }));
  expect(await screen.findByRole("button", { name: "Check out" })).toBeTruthy();
  expect(screen.getByText(/^Checked in at/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Check in" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Check out" }));
  expect(await screen.findByText(/worked 8h 30m/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Check out" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Check in" })).toBeNull();
  expect(calls.filter((c) => c.method === "POST" && c.url.includes("check-")).map((c) => c.url)).toEqual([
    "/api/attendance/check-in/",
    "/api/attendance/check-out/",
  ]);
  expect(calls.find((c) => c.url === "/api/attendance/check-in/")?.auth).toBe("Bearer a1");
});

test("shows the server's reason when check-in is refused", async () => {
  mockApi({
    ...loggedInRoutes("EMPLOYEE"),
    "GET /api/attendance/today/": { record: null },
    "POST /api/attendance/check-in/": Response.json(["You are on approved leave today."], { status: 400 }),
  });
  renderApp("/");
  fireEvent.click(await screen.findByRole("button", { name: "Check in" }));
  expect((await screen.findByRole("alert")).textContent).toBe("You are on approved leave today.");
  expect(screen.getByRole("button", { name: "Check in" })).toBeTruthy();
});

test("already checked in shows the check-out button after a reload", async () => {
  mockApi({
    ...loggedInRoutes("EMPLOYEE"),
    "GET /api/attendance/today/": { record: { check_in: IN, check_out: null, worked_minutes: null } },
  });
  renderApp("/");
  expect(await screen.findByRole("button", { name: "Check out" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Check in" })).toBeNull();
});
