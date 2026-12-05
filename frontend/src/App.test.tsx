import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import App from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function submit() {
  fireEvent.change(screen.getByLabelText("Username"), { target: { value: "asha" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "x" } });
  fireEvent.click(screen.getByRole("button", { name: "Log in" }));
}

test("shows user and role after login", async () => {
  vi.stubGlobal("fetch", vi.fn()
    .mockResolvedValueOnce(Response.json({ access: "t" }))
    .mockResolvedValueOnce(Response.json({ username: "asha", role: "HR" })));
  render(<App />);
  submit();
  expect(await screen.findByText("Welcome, asha (HR)")).toBeTruthy();
});

test("shows error on wrong password", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status: 401 })));
  render(<App />);
  submit();
  expect((await screen.findByRole("alert")).textContent).toBe("Wrong username or password");
});
