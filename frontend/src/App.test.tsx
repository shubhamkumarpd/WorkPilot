import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import App from "./App";

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.unstubAllGlobals();
});

async function submit() {
  await screen.findByLabelText("Username");
  fireEvent.change(screen.getByLabelText("Username"), { target: { value: "asha" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "x" } });
  fireEvent.click(screen.getByRole("button", { name: "Log in" }));
}

test("shows user and role after login", async () => {
  vi.stubGlobal("fetch", vi.fn()
    .mockResolvedValueOnce(Response.json({ access: "t", refresh: "r" }))
    .mockResolvedValueOnce(Response.json({ username: "asha", role: "HR" })));
  render(<App />);
  await submit();
  expect(await screen.findByText("Welcome, asha (HR)")).toBeTruthy();
});

test("shows error on wrong password", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status: 401 })));
  render(<App />);
  await submit();
  expect((await screen.findByRole("alert")).textContent).toBe("Wrong username or password");
});

test("restores session after reload using refresh token", async () => {
  sessionStorage.setItem("refresh", "old");
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(Response.json({ access: "t2", refresh: "new" }))
    .mockResolvedValueOnce(Response.json({ username: "asha", role: "HR" }));
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);
  expect(await screen.findByText("Welcome, asha (HR)")).toBeTruthy();
  expect(sessionStorage.getItem("refresh")).toBe("new");
});

test("expired refresh token shows login form and clears storage", async () => {
  sessionStorage.setItem("refresh", "dead");
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status: 401 })));
  render(<App />);
  expect(await screen.findByRole("button", { name: "Log in" })).toBeTruthy();
  expect(sessionStorage.getItem("refresh")).toBeNull();
});

test("logout clears token and calls the server", async () => {
  sessionStorage.setItem("refresh", "r");
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(Response.json({ access: "t", refresh: "r2" }))
    .mockResolvedValueOnce(Response.json({ username: "asha", role: "HR" }))
    .mockResolvedValueOnce(new Response(null, { status: 204 }));
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Log out" }));
  expect(await screen.findByRole("button", { name: "Log in" })).toBeTruthy();
  expect(sessionStorage.getItem("refresh")).toBeNull();
  expect(fetchMock.mock.calls[2][0]).toBe("/api/auth/logout/");
});
