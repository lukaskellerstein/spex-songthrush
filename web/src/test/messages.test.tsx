import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { Logged, Preferences } from "../api/messages";
import { error, fakeApi, me, renderAt, type Call } from "./server";

const changes = (calls: Call[]) => calls.filter((c) => c.method !== "GET" && !c.path.endsWith("/preview"));
const form = async (name: string | RegExp) => within(await screen.findByRole("form", { name }));
const confirmed = (answer = true) => {
  const confirm = vi.fn((_question: string) => answer);
  vi.stubGlobal("confirm", confirm);
  return confirm;
};

const targets = {
  teachers: [{ id: "t1", name: "Petr Dvořák" }],
  courses: [{ id: "c1", name: "Housle 45 min" }],
  instruments: ["flute", "violin"],
};
const routes = {
  "GET /messages/bulk/targets": { body: targets },
  "POST /messages/bulk/preview": { body: { recipients: 3, english: 1, opted_out: 2 } },
};
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

async function write(bulk: Awaited<ReturnType<typeof form>>) {
  await userEvent.selectOptions(bulk.getByLabelText("Komu"), "teacher");
  await bulk.findByRole("option", { name: "Petr Dvořák" });
  await userEvent.selectOptions(bulk.getByLabelText("Učitel"), "t1");
  await userEvent.type(bulk.getByLabelText("Předmět (česky)"), "Zavřeno");
  await userEvent.type(bulk.getByLabelText("Text (česky)"), "Zítra neučíme.");
  await userEvent.type(bulk.getByLabelText("Předmět (anglicky)"), "Closed");
  await userEvent.type(bulk.getByLabelText("Text (anglicky)"), "No lessons tomorrow.");
}

describe("the office's bulk email", () => {
  it("previews by count and asks before it sends", async () => {
    const calls = fakeApi(me("office"), { ...routes, "POST /messages/bulk": { body: { recipients: 3 } } });
    const confirm = confirmed(false);
    renderAt("/office/messages");
    const bulk = await form("Hromadný e-mail");
    await write(bulk);
    expect(
      await bulk.findByText("Dostane: 3 (z toho anglicky: 1). Oznámení vypnutá: 2."),
    ).toBeTruthy();
    expect(calls.filter((c) => c.path.endsWith("/preview")).at(-1)!.body).toEqual({ to: "teacher", target_id: "t1" });
    expect((bulk.getByLabelText("Text (anglicky)") as HTMLTextAreaElement).required).toBe(true);

    const send = bulk.getByRole("button", { name: "Odeslat e-mail" });
    await userEvent.click(send);
    await waitFor(() => expect(confirm).toHaveBeenCalledOnce());
    expect(confirm.mock.calls[0][0]).toContain("Počet rodin: 3");
    expect(changes(calls)).toEqual([]);

    confirm.mockReturnValue(true);
    await userEvent.click(send);
    expect((await bulk.findByRole("status")).textContent).toContain("Počet rodin: 3");
    const [sent] = changes(calls);
    expect(sent.body).toEqual({
      id: expect.stringMatching(UUID),
      to: "teacher",
      target_id: "t1",
      subject_cs: "Zavřeno",
      body_cs: "Zítra neučíme.",
      subject_en: "Closed",
      body_en: "No lessons tomorrow.",
    });
    // The form is empty again: a second press cannot send the same email.
    expect((bulk.getByLabelText("Text (česky)") as HTMLTextAreaElement).value).toBe("");
  });

  it("keeps the id when pressed again after a failure, and says why in plain words", async () => {
    const calls = fakeApi(me("office"), { ...routes, "POST /messages/bulk": error(422, "english_text_missing") });
    confirmed();
    renderAt("/office/messages");
    const bulk = await form("Hromadný e-mail");
    await write(bulk);
    const send = bulk.getByRole("button", { name: "Odeslat e-mail" });
    await userEvent.click(send);
    expect((await bulk.findByRole("alert")).textContent).toContain("čtou anglicky");
    await userEvent.click(send);
    await waitFor(() => expect(changes(calls)).toHaveLength(2));
    const [first, second] = changes(calls);
    expect(second.body.id).toBe(first.body.id);
    // Another text is another email.
    await userEvent.type(bulk.getByLabelText("Text (česky)"), " Děkujeme.");
    await userEvent.click(send);
    await waitFor(() => expect(changes(calls)).toHaveLength(3));
    expect(changes(calls)[2].body.id).not.toBe(first.body.id);
  });

  it("does not ask when nobody would get it", async () => {
    const calls = fakeApi(me("office"), {
      ...routes,
      "POST /messages/bulk/preview": { body: { recipients: 0, english: 0, opted_out: 0 } },
    });
    const confirm = confirmed();
    renderAt("/office/messages");
    const bulk = await form("Hromadný e-mail");
    await userEvent.type(bulk.getByLabelText("Předmět (česky)"), "x");
    await userEvent.type(bulk.getByLabelText("Text (česky)"), "y");
    await userEvent.click(bulk.getByRole("button", { name: "Odeslat e-mail" }));
    expect((await bulk.findByRole("alert")).textContent).toBe("Tento e-mail by nikdo nedostal.");
    expect(confirm).not.toHaveBeenCalled();
    expect(changes(calls)).toEqual([]);
  });
});

const logged: Logged = {
  id: "m1",
  channel: "email",
  kind: "invoice",
  name: "Eva Nováková",
  address: "eva@home.test",
  subject: "Faktura 2026-0001",
  body: "Dobrý den,\n\ncelkem 7 800 Kč",
  status: "sent",
  queued_at: "2026-12-03T09:00:00Z",
  sent_at: "2026-12-03T09:00:02Z",
};
const link: Logged = {
  ...logged,
  id: "m2",
  kind: "signin_link",
  subject: "Přihlášení do Songthrush",
  body: null,
  status: "queued",
  sent_at: null,
};

describe("the office's sent log", () => {
  it("shows what went to whom and when, searches and loads older pages", async () => {
    const calls = fakeApi(me("office"), {
      "GET /messages/log?q=&offset=0": { body: { items: [link, logged], more: true } },
      "GET /messages/log?q=&offset=2": {
        body: { items: [logged, { ...logged, id: "m3", name: "Starší Rodič" }], more: false },
      },
      "GET /messages/log?q=eva&offset=0": { body: { items: [], more: false } },
    });
    renderAt("/office/sent");
    const invoice = within(await screen.findByRole("region", { name: "Eva Nováková, Faktura" }));
    expect(invoice.getByText("E-mail: eva@home.test")).toBeTruthy();
    expect(invoice.getByText(/Zařazeno .*10:00 · odesláno .*10:00/)).toBeTruthy();
    expect(invoice.getByText(/celkem 7 800 Kč/)).toBeTruthy();
    const hidden = within(screen.getByRole("region", { name: "Eva Nováková, Odkaz pro přihlášení" }));
    expect(hidden.getByText("Text s odkazem pro přihlášení se nezobrazuje.")).toBeTruthy();
    expect(hidden.getByText(/čeká na odeslání/)).toBeTruthy();

    await userEvent.click(screen.getByRole("button", { name: "Starší zprávy" }));
    expect(await screen.findByRole("region", { name: "Starší Rodič, Faktura" })).toBeTruthy();
    expect(screen.getAllByRole("region")).toHaveLength(3); // none twice
    expect(screen.queryByRole("button", { name: "Starší zprávy" })).toBeNull();

    await userEvent.type(screen.getByLabelText("Hledat jméno, adresu nebo text"), "eva");
    await userEvent.click(screen.getByRole("button", { name: "Hledat" }));
    expect(await screen.findByText("Žádné zprávy.")).toBeTruthy();
    expect(calls.at(-1)!.path).toBe("/messages/log?q=eva&offset=0");
  });

  it("stays newest first when messages arrived after the log was opened", async () => {
    const row = (id: string, queued_at: string): Logged => ({ ...logged, id, name: id, queued_at });
    fakeApi(me("office"), {
      "GET /messages/log?q=&offset=0": {
        body: { items: [row("b", "2026-12-03T09:00:00Z"), row("c", "2026-12-03T08:00:00Z")], more: true },
      },
      // Pushed down by new ones: the next page starts with rows newer than those shown.
      // As text, "09:00:00.5Z" would sort before "09:00:00Z"; as a time it is later.
      "GET /messages/log?q=&offset=2": {
        body: { items: [row("a", "2026-12-03T09:00:00.500000Z"), row("d", "2026-12-03T07:00:00Z")], more: false },
      },
    });
    renderAt("/office/sent");
    await userEvent.click(await screen.findByRole("button", { name: "Starší zprávy" }));
    await screen.findByRole("region", { name: "d, Faktura" });
    expect(screen.getAllByRole("region").map((r) => r.getAttribute("aria-label"))).toEqual(
      ["a", "b", "c", "d"].map((name) => `${name}, Faktura`),
    );
  });
});

const allOn: Preferences = {
  email: {
    trial_invitation: true,
    place_offer: true,
    lesson_cancellation: true,
    lesson_moved: true,
    makeup_booking: true,
    announcement: true,
  },
  sms: { lesson_cancellation: true },
};

describe("the parent's choices", () => {
  it.each([
    ["cs", "Které zprávy chcete dostávat", "Oznámení školy", "Lekce zrušená v týž den", "Uložit", "Uloženo."],
    ["en", "Which messages you get", "School announcements", "A lesson cancelled on the same day", "Save", "Saved."],
  ] as const)("saves the seven switches (%s)", async (language, title, announcement, sms, save, saved) => {
    const chosen = {
      email: { ...allOn.email, announcement: false },
      sms: { lesson_cancellation: false },
    };
    const calls = fakeApi(me("parent", language), {
      "GET /messages/family/preferences": { body: allOn },
      "PUT /messages/family/preferences": { body: chosen },
    });
    renderAt("/family/messages");
    const choices = await form(title);
    expect(choices.getAllByRole("checkbox")).toHaveLength(7);
    await userEvent.click(choices.getByLabelText(announcement));
    await userEvent.click(choices.getByLabelText(sms));
    await userEvent.click(choices.getByRole("button", { name: save }));
    expect((await choices.findByRole("status")).textContent).toBe(saved);
    expect(changes(calls)[0].body).toEqual(chosen);
    expect(changes(calls)[0].headers["X-Requested-With"]).toBe("songthrush");
    expect((choices.getByLabelText(announcement) as HTMLInputElement).checked).toBe(false);
  });

  it("says so when the account has no family", async () => {
    fakeApi(me("parent", "en"), { "GET /messages/family/preferences": error(404, "family_not_found") });
    renderAt("/family/messages");
    expect((await screen.findByRole("alert")).textContent).toBe("This family does not exist.");
  });
});
