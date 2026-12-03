import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { Role } from "../api/identity";
import { fakeApi, me, renderAt } from "./server";

const path = () => screen.getByTestId("path").textContent;

describe("role areas", () => {
  it.each([
    ["parent", "/family", "Rodina"],
    ["teacher", "/teacher", "Učitel"],
    ["office", "/office", "Kancelář"],
    ["director", "/director", "Ředitel"],
  ] as [Role, string, string][])("%s lands in %s and can sign out", async (role, home, title) => {
    const calls = fakeApi(me(role));
    renderAt("/");
    expect(await screen.findByRole("heading", { name: title })).toBeTruthy();
    expect(path()).toBe(home);
    await userEvent.click(screen.getByRole("button", { name: "Odhlásit se" }));
    await waitFor(() => expect(path()).toBe("/signin"));
    expect(calls.some((c) => c.method === "POST" && c.path === "/identity/signout")).toBe(true);
  });

  it.each([
    ["parent", "/director", "/family"],
    ["parent", "/office/accounts", "/family"],
    ["teacher", "/office", "/teacher"],
    ["teacher", "/family", "/teacher"],
    ["office", "/director", "/office"],
    ["office", "/teacher", "/office"],
    ["director", "/family", "/director"],
  ] as [Role, string, string][])("%s opening %s is sent to %s", async (role, from, to) => {
    fakeApi(me(role));
    renderAt(from);
    await waitFor(() => expect(path()).toBe(to));
  });

  it("lets the director into the office area", async () => {
    fakeApi(me("director"));
    renderAt("/office");
    expect(await screen.findByRole("heading", { name: "Kancelář" })).toBeTruthy();
    expect(path()).toBe("/office");
  });

  it.each(["/", "/family", "/teacher", "/office/accounts", "/director", "/nowhere"])(
    "sends a stranger from %s to sign-in",
    async (from) => {
      fakeApi(null);
      renderAt(from);
      await waitFor(() => expect(path()).toBe("/signin"));
    },
  );

  it("keeps staff areas in Czech, without a switch", async () => {
    localStorage.setItem("st_language", "en");
    fakeApi(me("office"));
    renderAt("/office");
    expect(await screen.findByRole("button", { name: "Odhlásit se" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "English" })).toBeNull();
    expect(document.documentElement.lang).toBe("cs");
  });

  it("shows a parent the family's language and lets them switch", async () => {
    fakeApi(me("parent", "en"));
    renderAt("/family");
    expect(await screen.findByRole("heading", { name: "Family" })).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Česky" }));
    expect(screen.getByRole("heading", { name: "Rodina" })).toBeTruthy();
    expect(localStorage.getItem("st_language")).toBe("cs");
  });
});
