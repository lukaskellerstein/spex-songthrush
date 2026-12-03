import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { error, fakeApi, me, renderAt } from "./server";

const path = () => screen.getByTestId("path").textContent;

async function staffForm(name = "Učitelé a kancelář") {
  return within(await screen.findByRole("form", { name }));
}

describe("sign-in page", () => {
  it("shows a server error in the chosen language", async () => {
    fakeApi(null, { "POST /identity/signin/password": error(401, "invalid_credentials") });
    renderAt("/signin");
    const form = await staffForm();
    await userEvent.type(form.getByLabelText("E-mail"), "a@x.test");
    await userEvent.type(form.getByLabelText("Heslo"), "wrong password");
    await userEvent.click(form.getByRole("button", { name: "Přihlásit se" }));
    expect((await screen.findByRole("alert")).textContent).toBe("Nesprávný e-mail nebo heslo.");
    await userEvent.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByRole("alert").textContent).toBe("Wrong email or password.");
  });

  it("fills in the numbers of an error", async () => {
    fakeApi(null, { "POST /identity/signin/link-request": error(429, "too_many_attempts", { minutes: 15 }) });
    renderAt("/signin");
    const form = within(await screen.findByRole("form", { name: "Rodiče" }));
    await userEvent.type(form.getByLabelText("E-mail"), "a@x.test");
    await userEvent.click(form.getByRole("button", { name: "Poslat odkaz" }));
    expect((await screen.findByRole("alert")).textContent).toContain("za 15 minut");
  });

  it("signs staff in and takes them to their area", async () => {
    const calls = fakeApi(null, { "POST /identity/signin/password": { body: me("office") } });
    renderAt("/signin");
    const form = await staffForm();
    await userEvent.type(form.getByLabelText("E-mail"), "o@x.test");
    await userEvent.type(form.getByLabelText("Heslo"), "a long password");
    await userEvent.click(form.getByRole("button", { name: "Přihlásit se" }));
    await waitFor(() => expect(path()).toBe("/office"));
    expect(calls.at(-1)!.body).toEqual({ email: "o@x.test", password: "a long password" });
  });

  it("answers a link request without saying whether the address is known", async () => {
    fakeApi(null, { "POST /identity/signin/link-request": { status: 202, body: {} } });
    renderAt("/signin");
    const form = within(await screen.findByRole("form", { name: "Rodiče" }));
    await userEvent.type(form.getByLabelText("E-mail"), "a@x.test");
    await userEvent.click(form.getByRole("button", { name: "Poslat odkaz" }));
    expect((await screen.findByRole("status")).textContent).toContain("Pokud tuto adresu známe");
  });
});

describe("sign-in link page", () => {
  it("uses the link only when the button is pressed", async () => {
    const calls = fakeApi(null, { "POST /identity/signin/link": { body: me("parent", "en") } });
    renderAt("/signin/link#token=abc123");
    const button = await screen.findByRole("button", { name: "Přihlásit se" });
    expect(calls.filter((c) => c.method === "POST")).toEqual([]);
    await userEvent.click(button);
    await waitFor(() => expect(path()).toBe("/family"));
    expect(calls.find((c) => c.method === "POST")!.body).toEqual({ token: "abc123" });
    expect(await screen.findByRole("heading", { name: "Family" })).toBeTruthy();
  });

  it("says when the link no longer works", async () => {
    fakeApi(null, { "POST /identity/signin/link": error(401, "link_invalid") });
    renderAt("/signin/link#token=used");
    await userEvent.click(await screen.findByRole("button", { name: "Přihlásit se" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Odkaz už byl použit");
    expect(screen.getByRole("link", { name: "Požádat o nový odkaz" })).toBeTruthy();
  });

  it("without a token offers a new link", async () => {
    fakeApi(null);
    renderAt("/signin/link");
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Přihlásit se" })).toBeNull();
  });
});
