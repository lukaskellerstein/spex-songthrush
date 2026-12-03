import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { accounts, error, fakeApi, me, renderAt } from "./server";

const list = { "GET /identity/accounts": { body: accounts } };

async function roleOptions() {
  const select = await screen.findByLabelText("Role");
  return within(select).getAllByRole("option").map((option) => option.textContent);
}

describe("accounts screen", () => {
  it("offers the director office and teacher accounts", async () => {
    fakeApi(me("director"), list);
    renderAt("/director/accounts");
    expect(await roleOptions()).toEqual(["kancelář", "učitel"]);
  });

  it("offers the office teacher accounts only", async () => {
    fakeApi(me("office"), list);
    renderAt("/office/accounts");
    expect(await roleOptions()).toEqual(["učitel"]);
  });

  it("creates an account and shows a refusal in plain words", async () => {
    const calls = fakeApi(me("office"), { ...list, "POST /identity/accounts": error(409, "email_taken") });
    renderAt("/office/accounts");
    const form = within(await screen.findByRole("form", { name: "Nový účet" }));
    await userEvent.type(form.getByLabelText("Jméno"), "Eva");
    await userEvent.type(form.getByLabelText("E-mail"), "eva@x.test");
    await userEvent.type(form.getByLabelText("Heslo"), "a long password");
    await userEvent.click(form.getByRole("button", { name: "Vytvořit účet" }));
    expect((await screen.findByRole("alert")).textContent).toContain("už existuje");
    expect(calls.at(-1)!.body).toEqual({
      name: "Eva",
      email: "eva@x.test",
      password: "a long password",
      role: "teacher",
    });
  });

  it("asks before blocking an account", async () => {
    const calls = fakeApi(me("office"), {
      ...list,
      "POST /identity/accounts/a1/deactivate": { body: { ...accounts[0], active: false } },
    });
    const confirm = vi.fn(() => false);
    vi.stubGlobal("confirm", confirm);
    renderAt("/office/accounts");
    const button = await screen.findByRole("button", { name: "Zablokovat" });
    await userEvent.click(button);
    expect(confirm).toHaveBeenCalledOnce();
    expect(calls.filter((c) => c.method === "POST")).toEqual([]);
    confirm.mockReturnValue(true);
    await userEvent.click(button);
    await waitFor(() =>
      expect(calls.some((c) => c.path === "/identity/accounts/a1/deactivate")).toBe(true),
    );
  });

  it("sets a new password", async () => {
    const calls = fakeApi(me("director"), { ...list, "POST /identity/accounts/a1/password": { status: 204 } });
    renderAt("/director/accounts");
    await userEvent.click(await screen.findByRole("button", { name: "Nastavit heslo" }));
    await userEvent.type(screen.getByLabelText("Nové heslo pro Petr Dvořák"), "another password");
    await userEvent.click(screen.getByRole("button", { name: "Uložit" }));
    expect((await screen.findByRole("status")).textContent).toContain("bylo změněno");
    expect(calls.at(-1)!.body).toEqual({ password: "another password" });
  });

  it("goes back to sign-in when the session has ended", async () => {
    fakeApi(me("office"), { "GET /identity/accounts": error(401, "not_signed_in") });
    renderAt("/office/accounts");
    await waitFor(() => expect(screen.getByTestId("path").textContent).toBe("/signin"));
  });
});
